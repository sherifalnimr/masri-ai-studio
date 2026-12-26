"""Script to finished video: real speech first, then pictures timed to it."""
import hashlib
import io
import logging
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import wave
from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from masri.core import paths
from masri.pictures.commons import credit_lines
from masri.script import scenes as script
from masri.voice import clones
from masri.voice.engine import BEST, VoiceError, get_engine

from .styles import STYLES

log = logging.getLogger("masri.video")
FPS = 25
LINE_GAP, SCENE_GAP, FADE = 0.18, 0.5, 0.28
QUALITY = {"720p": (1280, 720), "1080p": (1920, 1080)}


class ProductionError(RuntimeError):
    """A problem with a message that can be shown to the user."""


class Cancelled(Exception):
    pass


@dataclass
class Context:
    size: tuple
    fps: int = FPS
    images: list = field(default_factory=list)
    levels: np.ndarray = field(default_factory=lambda: np.zeros(0))


@dataclass
class Result:
    video: Path
    subtitles: Path
    audio: Path
    seconds: float
    credits: Path = None


def tool(name="ffmpeg"):
    # Apps opened from Finder do not see Homebrew's folder, so look there too.
    found = shutil.which(name) or next(
        (p for p in (f"/opt/homebrew/bin/{name}", f"/usr/local/bin/{name}") if Path(p).exists()), None)
    if found:
        return found
    try:  # the copy that is installed together with the app
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        raise ProductionError("برنامج FFmpeg مش موجود على الجهاز.") from None


@lru_cache(maxsize=1)
def _encoder():
    listed = subprocess.run([tool("ffmpeg"), "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    if sys.platform == "darwin" and "h264_videotoolbox" in listed:
        return ["-c:v", "h264_videotoolbox", "-q:v", "62", "-allow_sw", "1"]
    if "libx264" in listed:
        return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19"]
    raise ProductionError("نسخة FFmpeg دي مش بتدعم فيديو H.264.")


def exports_dir():
    return Path.home() / ("Videos" if sys.platform == "win32" else "Movies") / "MasriAIStudio"


def _speak(text, voice, steps=BEST):
    """Each sentence is recorded once per voice, so changing only the video style is quick."""
    engine = get_engine()
    folder = clones.cache_folder(voice) if clones.is_clone(voice) else paths.data_dir() / "cache" / "voice"

    def place(quality):
        name = f"{type(engine).__name__}|{voice}|{text}" + ("" if quality == BEST else f"|{quality}")
        return folder / f"{hashlib.sha256(name.encode()).hexdigest()[:32]}.npz"

    for saved in dict.fromkeys((place(BEST), place(steps)) if steps != BEST else (place(BEST),)):
        if not saved.exists():
            continue
        try:
            with np.load(saved) as data:
                return data["audio"].astype(np.float32) / 32767, int(data["rate"])
        except Exception:
            saved.unlink(missing_ok=True)
    audio = engine.speak(text, voice, steps)
    saved = place(steps)
    folder.mkdir(parents=True, exist_ok=True)
    partial = saved.with_suffix(".tmp.npz")
    np.savez(partial, audio=(audio * 32767).astype(np.int16), rate=engine.sample_rate)
    partial.replace(saved)
    for old in sorted(folder.glob("*.npz"), key=lambda f: f.stat().st_mtime)[:-1000]:
        old.unlink(missing_ok=True)
    return audio, engine.sample_rate


def _narrate(scenes, voice, cancel, steps=BEST):
    """Speaks every line and sets all times from the real sound lengths."""
    yield 0.01, "بجهّز محرك الصوت (ممكن ياخد دقيقة)"
    parts, position = [], 0
    total, done = sum(len(s.lines) for s in scenes), 0
    for scene in scenes:
        for line in scene.lines:
            if cancel.is_set():
                raise Cancelled
            yield 0.03 + 0.42 * done / total, f"بسجّل الصوت: جملة {done + 1} من {total}"
            try:
                audio, rate = _speak(line.text, voice, steps)
            except VoiceError:
                if cancel.is_set():
                    raise Cancelled from None
                raise
            if line is scene.lines[0]:
                scene.start = position / rate
            line.start, line.end = position / rate, (position + len(audio)) / rate
            gap = np.zeros(int(rate * (SCENE_GAP if line is scene.lines[-1] else LINE_GAP)), np.float32)
            parts += [audio, gap]
            position += len(audio) + len(gap)
            done += 1
        scene.end = position / rate
    return np.concatenate(parts), rate


def _write_wav(path, audio, rate):
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())


def _levels(audio, rate, frames):
    """Loudness per video frame, 0 to 1, used to move the mouth."""
    step = rate / FPS
    out = np.array([np.sqrt(np.mean(np.square(audio[int(n * step):int((n + 1) * step)]))) if int(n * step) < len(audio) else 0
                    for n in range(frames)])
    top = np.percentile(out, 95) if len(out) else 0
    return np.clip(out / top, 0, 1) if top > 0 else out


def _paint(scenes, style, ctx, frames):
    """Yields every frame in order, cross-fading between scenes."""
    painter, previous = None, None
    for index, scene in enumerate(scenes):
        first = round(scene.start * FPS)
        last = frames if index == len(scenes) - 1 else round(scenes[index + 1].start * FPS)
        painter = STYLES[style](scene, index, ctx)
        image = None
        for n in range(first, last):
            image = painter.frame(n / FPS)
            mix = (n - first + 1) / (FADE * FPS)
            yield Image.blend(previous, image, mix) if previous is not None and mix < 1 else image
        previous = image


def validate(path, seconds, size):
    """Plays the finished file from start to end and measures what came out."""
    def play(*wanted):
        return subprocess.run([tool(), "-v", "error", "-i", str(path), *wanted, "-"], capture_output=True)

    pictures = play("-map", "0:v:0", "-progress", "pipe:1", "-nostats", "-f", "null")
    first = play("-map", "0:v:0", "-frames:v", "1", "-f", "image2pipe", "-c:v", "png")
    sound = play("-map", "0:a:0", "-ac", "1", "-ar", "8000", "-f", "s16le")
    counts = re.findall(rb"^frame=\s*(\d+)", pictures.stdout, re.M)
    shown = int(counts[-1]) / FPS if counts else 0
    heard = len(sound.stdout) / 2 / 8000
    try:
        with Image.open(io.BytesIO(first.stdout)) as image:
            found = image.size
    except OSError:
        found = None
    complaints = b"".join(r.stderr for r in (pictures, first, sound)).strip()
    if (found != size or abs(shown - seconds) >= 0.25 or abs(heard - seconds) >= 0.25 or complaints
            or any(r.returncode for r in (pictures, first, sound))):
        log.error("Validation failed: wanted %.2fs %s, got %.2fs of pictures, %.2fs of sound, %s; FFmpeg said %s",
                  seconds, size, shown, heard, found, complaints[-600:])
        raise ProductionError("ملف الفيديو طلع فيه مشكلة، وما اتحفظش.")


def produce(name, text, voice, style, quality="1080p", images=(), cancel=None, steps=BEST):
    """Generator: yields (fraction, message) and finally a Result."""
    cancel = cancel or threading.Event()
    scenes = script.split_scenes(text)
    if not scenes:
        raise ProductionError("اكتب النص الأول.")
    if style not in STYLES:
        raise ProductionError("اختار شكل الفيديو.")
    images = [str(i) for i in images or ()]
    if style == "شرح بالصور" and not images:
        raise ProductionError("الشكل ده محتاج صورة واحدة على الأقل. ارفع الصور وجرّب تاني.")
    _encoder()
    size = QUALITY[quality]
    exports_dir().mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(exports_dir()).free < 2 * 1024 ** 3:
        raise ProductionError("المساحة الفاضية أقل من 2 جيجا. فضّي مساحة وجرّب تاني.")

    try:
        audio, rate = yield from _narrate(scenes, voice, cancel, steps)
    finally:
        get_engine().unload()  # give the memory back before drawing
    seconds = len(audio) / rate
    frames = round(seconds * FPS)
    ctx = Context(size, images=images, levels=_levels(audio, rate, frames))

    with tempfile.TemporaryDirectory(prefix="masri-", ignore_cleanup_errors=True) as folder:
        work = Path(folder)
        _write_wav(work / "a.wav", audio, rate)
        (work / "s.srt").write_text(script.to_srt(scenes), encoding="utf-8")
        with open(work / "log", "w+b") as errors:
            process = subprocess.Popen(
                [tool("ffmpeg"), "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{size[0]}x{size[1]}",
                 "-r", str(FPS), "-i", "-", "-i", str(work / "a.wav"),
                 "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
                 "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", *_encoder(),
                 "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart", str(work / "v.mp4")],
                stdin=subprocess.PIPE, stderr=errors)
            try:
                for n, image in enumerate(_paint(scenes, style, ctx, frames)):
                    if cancel.is_set():
                        raise Cancelled
                    process.stdin.write(image.tobytes())
                    if n % 10 == 0:
                        yield 0.45 + 0.5 * n / frames, f"برسم الفيديو: {round(100 * n / frames)}٪"
                process.stdin.close()
                if process.wait(timeout=300):
                    raise BrokenPipeError
            except (BrokenPipeError, subprocess.TimeoutExpired) as error:
                errors.seek(0)
                log.error("FFmpeg failed: %s", errors.read()[-2000:])
                raise ProductionError("حصلت مشكلة أثناء حفظ الفيديو.") from error
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
        log.info("Drawing finished: %d frames", frames)
        yield 0.96, "براجع ملف الفيديو"
        validate(work / "v.mp4", seconds, size)
        safe = re.sub(r"[^\w \-]", "", name).strip()[:60] or "video"
        base = exports_dir() / f"{safe} {datetime.now():%Y-%m-%d %H.%M.%S}"
        target, copy = base, 2
        while target.exists():
            target, copy = base.with_name(f"{base.name} ({copy})"), copy + 1
        target.mkdir()
        files = {}
        credits = credit_lines(images) if style == "شرح بالصور" else []
        if credits:
            (target / "picture-credits.txt").write_text(
                "Pictures from Wikimedia Commons, cropped and animated:\n\n" + "\n".join(credits) + "\n", encoding="utf-8")
        for source, final in (("v.mp4", "video.mp4"), ("s.srt", "subtitles.srt"), ("a.wav", "narration.wav")):
            files[source] = Path(shutil.move(str(work / source), str(target / final)))
    log.info("Video finished: %s", target)
    yield Result(files["v.mp4"], files["s.srt"], files["a.wav"], seconds,
                 target / "picture-credits.txt" if credits else None)
