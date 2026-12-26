"""Free pictures from Wikimedia Commons. Needs the internet, but no account.

Only pictures that are public domain, CC0 or CC BY are offered. "Share-alike" pictures are left
out because they would put conditions on the finished video.
"""
import hashlib
import html
import io
import json
import logging
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path

from PIL import Image, ImageOps

from masri import __version__
from masri.core import paths

log = logging.getLogger("masri.pictures")
API = "https://commons.wikimedia.org/w/api.php"
HOSTS = {"commons.wikimedia.org", "upload.wikimedia.org", "thumb.wikimedia.org"}
AGENT = f"MasriAIStudio/{__version__} (personal desktop video app, one user) Python-urllib"
FREE = "P6216=Q19652|P275=Q6938433|P275=Q20007257|P275=Q14947546|P275=Q19125117"
ALLOWED = re.compile(r"^(public domain|pd\b|cc0|cc by \d)", re.I)
LIMIT = 40 * 1024 * 1024
Image.MAX_IMAGE_PIXELS = 120_000_000


class PictureError(RuntimeError):
    """A problem with a message that can be shown to the user."""


@dataclass(frozen=True)
class Picture:
    page: int
    title: str
    author: str
    license: str
    source: str
    preview: str

    @property
    def credit(self):
        return f'"{self.title}" by {self.author}, {self.license}, {self.source}'


def folder():
    return Path.home() / "Pictures" / "MasriAIStudio"


def _plain(value):
    value = re.sub(r'<span[^>]*display:\s*none[^>]*>.*?</span>', "", value or "", flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", value))).strip()


def _context():
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def _fetch(url):
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in HOSTS:
        raise PictureError("مصدر الصورة مش معروف، فما نزلناهاش.")
    try:
        request = urllib.request.Request(url, headers={"User-Agent": AGENT})
        with urllib.request.urlopen(request, timeout=30, context=_context()) as reply:
            data = reply.read(LIMIT + 1)
    except urllib.error.HTTPError as error:
        log.error("Commons answered %s for %s", error.code, url)
        raise PictureError("موقع الصور مشغول دلوقتي. استنى دقيقة وجرّب تاني.") from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        log.error("Commons is not reachable: %s", error)
        raise PictureError("مش قادرين نوصل لموقع الصور. اتأكد من الإنترنت.") from error
    if len(data) > LIMIT:
        raise PictureError("الصورة دي كبيرة جدا. اختار صورة تانية.")
    return data


def _ask(**query):
    data = json.loads(_fetch(API + "?" + urllib.parse.urlencode(
        {"action": "query", "format": "json", "formatversion": 2, "prop": "imageinfo", **query})))
    if "error" in data:
        log.error("Commons error: %s", data["error"])
        raise PictureError("موقع الصور ما فهمش البحث. جرّب كلمات تانية.")
    return sorted(data.get("query", {}).get("pages", []), key=lambda p: p.get("index", 0))


def search(words, count=20):
    words = re.sub(r"[^\w\s\-]", " ", words or "").strip()[:120]
    if not words:
        raise PictureError("اكتب بتدوّر على إيه.")
    pages = _ask(generator="search", gsrnamespace=6, gsrlimit=count,
                 gsrsearch=f"{words} filetype:bitmap filew:>1200 haswbstatement:{FREE}",
                 iiprop="url|mime|extmetadata", iiurlwidth=500,
                 iiextmetadatafilter="LicenseShortName|Artist|ObjectName")
    found = []
    for page in pages:
        info = (page.get("imageinfo") or [{}])[0]
        meta = {k: _plain(v.get("value")) for k, v in info.get("extmetadata", {}).items()}
        if not info.get("thumburl") or not ALLOWED.match(meta.get("LicenseShortName", "")):
            continue
        name = re.sub(r"^File:|\.\w{3,4}$", "", page["title"])
        found.append(Picture(page["pageid"], (meta.get("ObjectName") or name)[:120], (meta.get("Artist") or "Unknown")[:120],
                             meta["LicenseShortName"], info["descriptionurl"], info["thumburl"]))
    return found


def _credits_file():
    return paths.data_dir() / "picture-credits.json"


def _credits():
    try:
        return json.loads(_credits_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def download(picture):
    """Saves a full-screen copy to Pictures/MasriAIStudio and remembers who to credit."""
    name = re.sub(r"[^\w \-]", "", picture.title).strip()[:60] or "picture"
    target = folder() / f"{name} {picture.page}.jpg"
    if not target.exists():
        info = (_ask(pageids=picture.page, iiprop="url", iiurlwidth=1920) or [{}])[0].get("imageinfo", [{}])[0]
        url = info.get("thumburl") or info.get("url")
        if not url:
            raise PictureError("الصورة دي مش متاحة دلوقتي. اختار صورة تانية.")
        try:
            with Image.open(io.BytesIO(_fetch(url))) as opened:
                image = ImageOps.exif_transpose(opened).convert("RGB")
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            raise PictureError("ملف الصورة فيه مشكلة. اختار صورة تانية.") from error
        folder().mkdir(parents=True, exist_ok=True)
        partial = target.with_suffix(".partial")
        image.save(partial, "JPEG", quality=93)
        partial.replace(target)
    credits = _credits()
    credits[_digest(target)] = asdict(picture)
    _credits_file().parent.mkdir(parents=True, exist_ok=True)
    _credits_file().write_text(json.dumps(credits, ensure_ascii=False, indent=1), encoding="utf-8")
    return target


def credit_lines(files):
    """Credits for the downloaded pictures among these files. Matched by content, so copies count."""
    known, lines = _credits(), []
    for file in files:
        entry = known.get(_digest(file))
        if entry and (line := Picture(**entry).credit) not in lines:
            lines.append(line)
    return lines
