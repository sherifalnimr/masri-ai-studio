"""Voices copied from a recording, only with the owner's spoken agreement.

The recording is always the owner reading CONSENT aloud. The model needs to know the exact words of
the sample, so this both records the agreement and makes clips taken from elsewhere unusable.
Everything stays on this computer.
"""
import json
import re
import secrets
import shutil
import subprocess
import wave
from datetime import datetime, timezone

import numpy as np

from masri.core import paths

CONSENT = "أنا موافق إن صوتي يتستخدم في عمل فيديوهات تعليمية بالبرنامج ده، وأقدر أمسحه في أي وقت."
RATE = 24000
SHORTEST, LONGEST = 3.5, 14.0


class CloneError(RuntimeError):
    """A problem with a message that can be shown to the user."""


def folder():
    return paths.data_dir() / "voices"


def cache_folder(voice):
    return paths.data_dir() / "cache" / "voice" / voice


def is_clone(voice):
    return bool(re.fullmatch(r"my-[0-9a-f]{12}", voice or ""))


def get(voice):
    if not is_clone(voice):
        return None
    try:
        return json.loads((folder() / voice / "voice.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def list_all():
    """(id, name) of every saved voice, newest first."""
    found = [(p.name, get(p.name)) for p in folder().glob("my-*")] if folder().exists() else []
    return [(i, d["name"]) for i, d in sorted(((i, d) for i, d in found if d), key=lambda x: x[1]["agreed_at"], reverse=True)]


def sample(voice):
    """What the voice engine needs: the recording, its words, and where to keep its analysis."""
    details = get(voice)
    if details is None:
        return None
    home = folder() / voice
    return {"audio": str(home / "voice.wav"), "text": details["words"], "prompt": str(home / "prompt.pt")}


def _read(recording):
    from masri.video.producer import tool
    result = subprocess.run([tool("ffmpeg"), "-v", "error", "-i", str(recording), "-t", "60", "-ac", "1", "-ar", str(RATE),
                             "-f", "f32le", "-"], capture_output=True)
    audio = np.frombuffer(result.stdout, dtype="<f4")
    if result.returncode or not len(audio):
        raise CloneError("ملف الصوت مش مفهوم. سجّل من الميكروفون أو ارفع ملف WAV أو MP3 أو M4A.")
    return audio


def _tidy(audio):
    """Cuts the silence at both ends and checks that the recording is good enough to copy."""
    step = RATE // 50
    loud = np.sqrt(np.mean(np.square(audio[:len(audio) // step * step].reshape(-1, step)), axis=1))
    peak = float(np.percentile(loud, 95)) if len(loud) else 0.0
    if peak < 0.01:
        raise CloneError("الصوت واطي جدا. قرّب من الميكروفون وسجّل تاني.")
    active = np.flatnonzero(loud > peak * 0.12)
    audio = audio[max(0, (active[0] - 5) * step):(active[-1] + 6) * step]
    seconds = len(audio) / RATE
    if seconds < SHORTEST:
        raise CloneError("التسجيل قصير. اقرا الجملة كلها بسرعتك العادية.")
    if seconds > LONGEST:
        raise CloneError("التسجيل طويل. سجّل الجملة المكتوبة بس، من غير كلام زيادة.")
    if np.mean(np.abs(audio) > 0.985) > 0.002:
        raise CloneError("الصوت عالي ومشوّش. ابعد شوية عن الميكروفون وسجّل تاني.")
    if float(np.percentile(loud[active[0]:active[-1] + 1], 8)) > peak * 0.3:
        raise CloneError("فيه دوشة في الخلفية. سجّل في مكان هادي من غير مزيكا.")
    return audio / np.abs(audio).max() * 0.85


def create(name, owner, recording, read_aloud, may_use):
    name, owner = (re.sub(r"\s+", " ", v or "").strip()[:40] for v in (name, owner))
    if not name or not owner:
        raise CloneError("اكتب اسم للصوت، واسم صاحب الصوت.")
    if not recording:
        raise CloneError("سجّل الجملة أو ارفع تسجيلها الأول.")
    if not (read_aloud and may_use):
        raise CloneError("لازم توافق على الشرطين. من غير موافقة صاحب الصوت مش هنقدر ننسخه.")
    audio = _tidy(_read(recording))
    voice = f"my-{secrets.token_hex(6)}"
    home = folder() / voice
    folder().mkdir(parents=True, exist_ok=True)
    folder().chmod(0o700)
    home.mkdir(mode=0o700)
    try:
        with wave.open(str(home / "voice.wav"), "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(RATE)
            out.writeframes((audio * 32767).astype("<i2").tobytes())
        (home / "voice.json").write_text(json.dumps({
            "name": name, "owner": owner, "words": CONSENT, "agreed_at": datetime.now(timezone.utc).isoformat(),
            "agreement": "The user confirmed that the owner read the consent sentence aloud and gave permission.",
        }, ensure_ascii=False, indent=1), encoding="utf-8")
    except BaseException:
        shutil.rmtree(home, ignore_errors=True)
        raise
    return voice


def delete(voice):
    """Removes the recording, its analysis and every sentence recorded with it. Finished videos stay."""
    if not is_clone(voice):
        raise CloneError("اختار صوت من أصواتك الأول.")
    for place in (folder() / voice, cache_folder(voice)):
        if place.exists():
            shutil.rmtree(place)
