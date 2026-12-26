import json
import sys
import threading
import time

import pytest

from masri.voice import engine as voices

# Stands in for the real worker: crashes on "mps" the way the Mac did, and works on "cpu".
FAKE = r'''
import json, os, signal, sys, time
import numpy as np
mode = sys.argv[2]
crash = sys.argv[0] and os.environ.get("CRASH", "")
if crash == "load" and mode == "mps":
    os.kill(os.getpid(), signal.SIGSEGV)
print(json.dumps({"ready": True, "rate": 24000}), flush=True)
for line in sys.stdin:
    job = json.loads(line)
    if crash == "speak" and mode == "mps":
        os.kill(os.getpid(), signal.SIGSEGV)
    if "slow" in job["text"]:
        time.sleep(30)
    quiet = crash == "silence" and mode == "mps"
    np.save(job["out"], np.full(24000, 0.0 if quiet else 0.4, dtype=np.float32))
    print(json.dumps({"ok": True}), flush=True)
'''


@pytest.fixture
def engine(ready, tmp_path, monkeypatch):
    script = tmp_path / "fake.py"
    script.write_text(FAKE)
    made = voices.VoiceTutEngine()
    made.command = (sys.executable, str(script))
    monkeypatch.setattr(made, "installed", lambda: True)
    monkeypatch.setattr(made, "_folder", lambda: tmp_path)
    monkeypatch.setattr(made, "_modes", lambda: [
        m for m in ("mps", "cpu") if not voices._failed_file().exists()
        or m not in json.loads(voices._failed_file().read_text())])
    yield made
    made.unload()


@pytest.mark.parametrize("crash", ["load", "speak", "silence"])
def test_graphics_failure_falls_back_to_the_processor(engine, monkeypatch, crash):
    monkeypatch.setenv("CRASH", crash)
    assert len(engine.speak("أهلا", "Ahmed")) == 24000
    assert engine._mode == "cpu"
    engine.unload()
    engine.speak("أهلا", "Ahmed")  # the failed mode is remembered
    assert json.loads(voices._failed_file().read_text()) == ["mps"]


def test_graphics_mode_is_kept_when_it_works(engine):
    engine.speak("أهلا", "Ahmed")
    assert engine._mode == "mps" and not voices._failed_file().exists()


def test_stop_ends_a_recording_quickly_and_does_not_blame_the_mode(engine):
    engine.load()
    threading.Timer(0.5, engine.stop).start()
    began = time.time()
    with pytest.raises(voices.VoiceError):
        engine.speak("slow", "Ahmed")
    assert time.time() - began < 5 and not voices._failed_file().exists()
    assert len(engine.speak("أهلا", "Ahmed")) == 24000


def test_model_files_are_placed_without_symbolic_links_on_windows(tmp_path, monkeypatch):
    from masri.voice import engine
    monkeypatch.setattr(engine.sys, "platform", "win32")
    source = tmp_path / "download"
    (source / "part").mkdir(parents=True)
    (source / "part" / "a.bin").write_bytes(b"one")
    for _ in range(2):
        engine._place(source, tmp_path / "model")
    placed = tmp_path / "model" / "part" / "a.bin"
    assert placed.samefile(source / "part" / "a.bin") and not placed.is_symlink()
    (source / "part" / "a.bin").unlink()
    (source / "part" / "a.bin").write_bytes(b"newer")
    engine._place(source, tmp_path / "model")
    assert placed.read_bytes() == b"newer"
