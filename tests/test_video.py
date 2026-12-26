import subprocess
import threading

import numpy as np
import pytest
from PIL import Image

from masri.video import producer, text as typo
from masri.video.styles import STYLES, icon_for
from masri.voice import engine as voices

TEXT = "النهارده عندنا فكرة جديدة. الـ AI بيوفر 30% من الوقت.\nيلا نبدأ."


class ToneEngine(voices.VoiceEngine):
    """Test sound only. Never offered in the app."""
    voices = voices.VoiceTutEngine.voices
    default_voice = "Ahmed"
    calls = 0

    def speak(self, text, voice, steps=32):
        ToneEngine.calls += 1
        t = np.arange(int(self.sample_rate * max(0.6, len(text) / 20))) / self.sample_rate
        return (0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)

    def load(self): ...
    def unload(self): ...


@pytest.fixture
def studio(ready, tmp_path, monkeypatch):
    monkeypatch.setattr(voices, "_engine", ToneEngine())
    monkeypatch.setattr(producer, "exports_dir", lambda: tmp_path / "out")
    monkeypatch.setitem(producer.QUALITY, "720p", (640, 360))
    ToneEngine.calls = 0
    return tmp_path


@pytest.mark.parametrize("style", list(STYLES))
def test_each_style_makes_a_valid_synchronised_video(studio, style):
    picture = studio / "p.png"
    Image.new("RGB", (300, 700), "teal").save(picture)
    *_, result = producer.produce("اختبار/..", TEXT, "Ahmed", style, "720p", [picture])
    assert result.video.exists() and result.subtitles.read_text(encoding="utf-8").count("-->") == 3
    assert result.video.resolve().is_relative_to((studio / "out").resolve())
    producer.validate(result.video, result.seconds, (640, 360))


def test_second_style_reuses_the_recording(studio):
    list(producer.produce("a", TEXT, "Ahmed", "Whiteboard", "720p"))
    first = ToneEngine.calls
    list(producer.produce("a", TEXT, "Ahmed", "Stickman", "720p"))
    assert ToneEngine.calls == first == 3


def test_cancel_leaves_no_files(studio):
    cancel = threading.Event()
    with pytest.raises(producer.Cancelled):
        for step in producer.produce("a", TEXT, "Ahmed", "Whiteboard", "720p", cancel=cancel):
            if step[0] > 0.5:
                cancel.set()
    assert list((studio / "out").iterdir()) == []


def test_pictures_style_needs_pictures(studio):
    with pytest.raises(producer.ProductionError):
        list(producer.produce("a", TEXT, "Ahmed", "شرح بالصور", "720p"))


def test_damaged_video_is_rejected(tmp_path):
    bad = tmp_path / "v.mp4"
    bad.write_bytes(b"nothing")
    with pytest.raises(producer.ProductionError):
        producer.validate(bad, 1, (640, 360))


def test_arabic_letters_join():
    font = typo.font(typo.HAND, 60)
    assert font.width("بيت") < sum(font.width(c) for c in "بيت") * 0.9


def test_no_automatic_picture_for_sacred_subjects():
    assert icon_for("فكرة جديدة") == "lightbulb"
    assert icon_for("كتاب الله") is None
