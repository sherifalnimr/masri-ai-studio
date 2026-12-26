"""Voice engines. The rest of the app only uses get_engine() and VoiceEngine."""
import importlib.util
import json
import logging
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from masri.core import paths

from . import clones

log = logging.getLogger("masri.voice")
# Refinement steps. The model makers support 16 for faster speech; it takes about half the time of 32.
FAST, BEST = 16, 32
# Exact versions, so a change by the authors cannot break or alter the voices.
MODEL = ("mohammedaly22/VoiceTut-TTS", "b36bdf4416864d84f47ca77ce3decf34f6ab16cc")
DECODER = ("k2-fsa/OmniVoice", "c5fdb5ccb189668d56333f77ba2629f4cd7535f4")


@dataclass(frozen=True)
class Voice:
    id: str
    name: str
    gender: str  # "male" or "female"


class VoiceError(RuntimeError):
    pass


class _WorkerDied(RuntimeError):
    pass


class _BadSound(RuntimeError):
    pass


def _failed_file():
    return paths.data_dir() / "voice-modes-that-failed.json"


class VoiceEngine:
    voices: tuple = ()
    default_voice = ""
    sample_rate = 24000

    def installed(self) -> bool: ...
    def load(self) -> None: ...
    def unload(self) -> None: ...
    def stop(self) -> None: ...
    def speak(self, text: str, voice: str, steps: int) -> np.ndarray: ...


def _place(source, link):
    """Makes `source` also appear at `link` without taking more space."""
    if sys.platform != "win32":
        if link.is_symlink() and link.resolve() != source.resolve():
            link.unlink()
        if not link.exists():
            link.symlink_to(source, target_is_directory=source.is_dir())
        return
    # Symbolic links need special rights on Windows, so files are hard-linked, or copied to another drive.
    source = source.resolve()
    if source.is_dir():
        link.mkdir(exist_ok=True)
        for child in source.iterdir():
            _place(child, link / child.name)
    elif not link.exists() or not (link.samefile(source) or link.stat().st_size == source.stat().st_size):
        link.unlink(missing_ok=True)
        try:
            os.link(source, link)
        except OSError:
            partial = link.with_name(link.name + ".partial")
            shutil.copyfile(source, partial)
            partial.replace(link)


class VoiceTutEngine(VoiceEngine):
    """VoiceTut-TTS by Mohammed Aly: Egyptian Arabic. Offline once the model is on the computer.

    The fine-tune is Apache-2.0, but its base model (OmniVoice) is listed as non-commercial.
    """

    voices = tuple(
        [Voice(i, n, "male") for i, n in (
            ("Ahmed", "أحمد"), ("Mohammed", "محمد"), ("Youssef", "يوسف"), ("Karim", "كريم"), ("Mostafa", "مصطفى"),
            ("Mahmoud", "محمود"), ("Ali", "علي"), ("Hassan", "حسن"), ("Tareq", "طارق"), ("Ramy", "رامي"),
            ("Shaker", "شاكر"), ("Yehia", "يحيى"))]
        + [Voice(i, n, "female") for i, n in (
            ("Yasmin", "ياسمين"), ("Mariam", "مريم"), ("Sarah", "سارة"), ("Rana", "رنا"), ("Hanan", "حنان"),
            ("Hadeer", "هدير"), ("Yara", "يارا"))]
    )
    default_voice = "Ahmed"
    command = (sys.executable, "-m", "masri.voice.worker")

    def __init__(self):
        self._process = None
        self._mode = None
        self._stopped = threading.Event()
        self._lock = threading.RLock()

    def installed(self):
        return all(importlib.util.find_spec(m) for m in ("voicetut_tts", "omnivoice"))

    @staticmethod
    def _folder():
        """One folder with the voice model and its sound decoder, linked from the shared download cache."""
        from huggingface_hub import snapshot_download

        def get(source, files):
            repo, revision = source
            try:
                found = Path(snapshot_download(
                    repo, revision=revision, local_files_only=True, allow_patterns=files))
                if all(any(found.glob(f)) for f in files):
                    return found
            except Exception:  # not on this computer yet
                pass
            log.info("Downloading %s", repo)
            return Path(snapshot_download(repo, revision=revision, allow_patterns=files))

        model = get(MODEL, ["*.json", "*.jinja", "model.safetensors", "reference_speakers/*.wav", "reference_speakers/*.json"])
        sound = get(DECODER, ["audio_tokenizer/*.json", "audio_tokenizer/*.safetensors"])
        folder = paths.data_dir() / "models" / "voicetut"
        folder.mkdir(parents=True, exist_ok=True)
        for source in [*model.iterdir(), sound / "audio_tokenizer"]:
            _place(source, folder / source.name)
        return folder

    @staticmethod
    def _modes():
        """Fastest first. A mode that failed on this computer is not tried again."""
        apple = sys.platform == "darwin" and platform.machine() == "arm64"
        found = (["mps"] if apple else []) + (["cuda"] if shutil.which("nvidia-smi") else []) + ["cpu"]
        try:
            failed = json.loads(_failed_file().read_text())
        except (OSError, ValueError):
            failed = []
        return [m for m in found if m not in failed or m == "cpu"]

    def _start(self, folder, mode):
        paths.logs_dir().mkdir(parents=True, exist_ok=True)
        root = Path(__file__).resolve().parents[2]
        with open(paths.logs_dir() / "voice.log", "a", encoding="utf-8") as output:
            output.write(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} starting on {mode}\n")
            output.flush()
            self._process = subprocess.Popen(
                [*self.command, str(folder), mode], cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=output, text=True, encoding="utf-8", env={**os.environ, "PYTHONUTF8": "1"})
        self._mode = mode
        ready = self._read()
        self.sample_rate = ready["rate"]
        log.info("Voice engine ready on %s", mode)

    def _read(self):
        line = self._process.stdout.readline()
        if not line:
            raise _WorkerDied(f"code {self._process.wait()}")
        return json.loads(line)

    def _give_up_on(self, mode, reason):
        log.error("Voice engine failed on %s: %s", mode, reason)
        self.unload()
        if self._stopped.is_set() or mode == "cpu":
            return
        try:
            failed = set(json.loads(_failed_file().read_text()))
        except (OSError, ValueError):
            failed = set()
        _failed_file().write_text(json.dumps(sorted(failed | {mode})))

    def load(self):
        with self._lock:
            if self._process is not None and self._process.poll() is None:
                return
            self._stopped.clear()
            if not self.installed():
                raise VoiceError("محرك الصوت لسه مش متثبت. اقفل البرنامج وافتحه تاني من ملف التشغيل.")
            try:
                folder = self._folder()
            except Exception as error:
                log.exception("Voice model is not available")
                raise VoiceError("تعذّر تنزيل موديل الصوت. اتأكد من الإنترنت وجرّب تاني.") from error
            for mode in self._modes():
                try:
                    return self._start(folder, mode)
                except (_WorkerDied, OSError, ValueError) as error:
                    self._give_up_on(mode, error)
                    if self._stopped.is_set():
                        break
            raise VoiceError("محرك الصوت ما اشتغلش. التفاصيل في ملف voice.log.")

    def stop(self):
        """Ends the current recording at once. Safe to call from another thread."""
        self._stopped.set()
        process = self._process
        if process is not None and process.poll() is None:
            process.kill()

    def unload(self):
        with self._lock:
            if self._process is not None:
                self._process.kill()
                self._process.wait()
                self._process.stdin.close()
                self._process.stdout.close()
                self._process = None

    def _record(self, text, voice, steps):
        with tempfile.TemporaryDirectory(prefix="masri-voice-", ignore_cleanup_errors=True) as folder:
            out = Path(folder) / "a.npy"
            self._process.stdin.write(json.dumps(
                {"text": text, "voice": voice, "out": str(out), "steps": steps, "sample": clones.sample(voice)}) + "\n")
            self._process.stdin.flush()
            reply = self._read()
            if not reply["ok"]:
                raise VoiceError("حصلت مشكلة أثناء تسجيل الصوت. جرّب تاني.")
            audio = np.load(out)
        if len(audio) < self.sample_rate // 5 or not np.isfinite(audio).all() or np.abs(audio).max() < 0.005:
            raise _BadSound("no usable sound")
        return np.clip(audio, -1, 1)

    def speak(self, text, voice, steps=BEST):
        if clones.is_clone(voice) and clones.sample(voice) is None:
            raise VoiceError("الصوت ده اتمسح. اختار صوت تاني.")
        with self._lock:
            while True:
                self.load()
                began = time.perf_counter()
                try:
                    audio = self._record(text, voice, steps)
                    log.info("%.1fs of speech in %.1fs on %s, %d steps", len(audio) / self.sample_rate,
                             time.perf_counter() - began, self._mode, steps)
                    return audio
                except (_WorkerDied, _BadSound, OSError) as error:
                    mode = self._mode
                    self._give_up_on(mode, error)
                    if self._stopped.is_set() or mode == "cpu":
                        raise VoiceError(f"الصوت ما طلعش للجملة دي: {text[:60]}") from error


_engine = VoiceTutEngine()


def get_engine() -> VoiceEngine:
    return _engine
