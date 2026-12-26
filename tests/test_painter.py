import json
import sys

import pytest
from PIL import Image

from masri.pictures import painter
from masri.ui import main_window as ui

FAKE = r'''
import json, os, signal, sys, time
mode = os.environ.get("PAINT", "")
if "installer" in sys.argv[1:]:
    from pathlib import Path
    home = Path(sys.argv[-1]); home.mkdir(parents=True, exist_ok=True)
    print(json.dumps({"stage": "model", "fraction": 0.5}), flush=True)
    (home / "ready.json").write_text("{}")
    print(json.dumps({"stage": "done", "fraction": 1.0}), flush=True)
    sys.exit()
job = json.loads(sys.stdin.readline())
print(json.dumps({"stage": "text", "fraction": 0.1}), flush=True)
if mode == "crash": os.kill(os.getpid(), signal.SIGSEGV)
if mode == "slow": time.sleep(30)
from PIL import Image
Image.new("RGB", (job["width"], job["height"]), "olive").save(job["out"], "JPEG")
print(json.dumps({"done": True}), flush=True)
'''


@pytest.fixture
def easel(ready, tmp_path, monkeypatch):
    script = tmp_path / "fake.py"
    script.write_text(FAKE)
    monkeypatch.setattr(painter, "supported", lambda: True)
    monkeypatch.setattr(painter, "SPACE", 0)
    monkeypatch.setattr(painter, "folder", lambda: tmp_path / "Pictures")
    run = painter._run

    def fake(command, job=None):
        kind = "installer" if "installer" in command[2] else "worker"
        return run([sys.executable, str(script), kind, *command[3:]], job)
    monkeypatch.setattr(painter, "_run", fake)
    return tmp_path


def test_install_then_draw_adds_the_picture(easel):
    assert not painter.ready()
    last = list(ui.install_painter())[-1]
    assert painter.ready() and "جاهز" in last[0]
    *_, final = ui.draw_picture("an old / book", ["mine.jpg"])
    assert final[7][0] == "mine.jpg" and Image.open(final[7][1]).size == painter.SIZE
    assert not list((easel / "Pictures").glob("*.partial"))


def test_crash_is_explained_and_leaves_nothing(easel, monkeypatch):
    list(painter.install())
    monkeypatch.setenv("PAINT", "crash")
    *_, final = ui.draw_picture("book", [])
    assert "status bad" in final[0] and list((easel / "Pictures").iterdir()) == []


def test_stop_ends_drawing(easel, monkeypatch):
    list(painter.install())
    monkeypatch.setenv("PAINT", "slow")
    steps = ui.draw_picture("book", [])
    while painter._running is None:
        next(steps)
    painter.stop()
    assert "وقفنا" in list(steps)[-1][0]


def test_not_enough_space(easel, monkeypatch):
    monkeypatch.setattr(painter, "SPACE", 10 ** 18)
    assert "7 جيجا" in list(ui.install_painter())[-1][0]
