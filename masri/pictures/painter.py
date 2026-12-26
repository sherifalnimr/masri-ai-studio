"""AI pictures with Bonsai Image 4B (Apache-2.0). Apple Silicon only; works offline once installed."""
import json
import logging
import platform
import random
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image

from masri.core import paths

from .commons import PictureError, folder

log = logging.getLogger("masri.painter")
ROOT = Path(__file__).resolve().parents[2]
SIZE = (1024, 576)  # the shape of the video; both sides must be multiples of 32
SPACE = 7 * 1024 ** 3
_running = None

STAGES = {
    "libraries": "بنركّب أدوات الرسم", "model": "بننزّل موديل الصور", "checking": "بنراجع الملفات",
    "text": "بيقرا الوصف", "load": "بيجهّز الموديل", "draw": "بيرسم الصورة", "finish": "بيخلّص الصورة", "done": "خلصنا",
}


class Stopped(Exception):
    pass


def supported():
    return sys.platform == "darwin" and platform.machine() == "arm64"


def home():
    return paths.data_dir() / "picture-maker"


def ready():
    return (home() / "ready.json").exists()


def stop():
    process = _running
    if process is not None and process.poll() is None:
        process.stopped = True
        process.kill()


def _run(command, job=None):
    """Runs a helper process and yields its answers. Raises Stopped or PictureError if it does not finish."""
    global _running
    paths.logs_dir().mkdir(parents=True, exist_ok=True)
    finished = False
    with open(paths.logs_dir() / "pictures.log", "a", encoding="utf-8") as output:
        output.write(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} {command[2]}\n")
        output.flush()
        process = subprocess.Popen(command, cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=output,
                                   text=True, encoding="utf-8")
        process.stopped = False
        _running = process
        try:
            if job is not None:
                process.stdin.write(json.dumps(job) + "\n")
            process.stdin.close()
            for line in process.stdout:
                answer = json.loads(line)
                finished = finished or answer.get("done") or answer.get("stage") == "done"
                if "stage" in answer:
                    yield answer["fraction"], STAGES[answer["stage"]]
            code = process.wait()
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()
            process.stdout.close()
            _running = None
    if process.stopped:
        raise Stopped
    if code or not finished:
        log.error("%s ended with code %s", command[2], code)
        raise PictureError("حصلت مشكلة. صانع الصور وقف، والتفاصيل في ملف pictures.log.")


def install():
    if not supported():
        raise PictureError("صانع الصور شغال على أجهزة Mac بمعالج Apple بس.")
    paths.data_dir().mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(paths.data_dir()).free < SPACE:
        raise PictureError("محتاجين 7 جيجا فاضية على الأقل. فضّي مساحة وجرّب تاني.")
    yield from _run([sys.executable, "-m", "masri.pictures.installer", str(home())])


def paint(description):
    """Generator: yields (fraction, message) and finally the path of the picture."""
    description = re.sub(r"\s+", " ", description or "").strip()[:600]
    if not description:
        raise PictureError("اكتب وصف الصورة الأول.")
    if not ready():
        raise PictureError("ركّب صانع الصور الأول.")
    seed = random.randrange(2 ** 31)
    folder().mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[^\w \-]", "", description).strip()[:50] or "picture"
    target = folder() / f"AI {name} {seed}.jpg"
    partial = target.with_suffix(".partial")
    began = time.perf_counter()
    try:
        yield from _run([str(home() / "env" / "bin" / "python"), "-m", "masri.pictures.painter_worker"],
                        {"model": str(home() / "model"), "prompt": description, "width": SIZE[0], "height": SIZE[1],
                         "seed": seed, "out": str(partial)})
        with Image.open(partial) as image:
            if image.size != SIZE:
                raise PictureError("الصورة طلعت فيها مشكلة. جرّب تاني.")
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)
    log.info("Picture made in %.0fs", time.perf_counter() - began)
    yield target
