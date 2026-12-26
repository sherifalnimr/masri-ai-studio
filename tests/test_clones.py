import sys
import wave

import numpy as np
import pytest

from masri.core import paths
from masri.ui import main_window as ui
from masri.video import producer
from masri.voice import clones
from masri.voice import engine as voices


def record(path, seconds=6.0, level=0.4, noise=0.002):
    t = np.arange(int(seconds * 24000)) / 24000
    words = np.sin(2 * np.pi * 160 * t) * (np.sin(2 * np.pi * 2.2 * t) > -0.4)
    audio = np.concatenate([np.zeros(24000), level * words, np.zeros(24000)])
    audio = np.clip(audio + np.random.default_rng(1).normal(0, noise, len(audio)), -1, 1)
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(24000)
        out.writeframes((audio * 32767).astype("<i2").tobytes())
    return str(path)


def test_voice_needs_agreement_and_details(ready, tmp_path):
    good = record(tmp_path / "a.wav")
    for refused in (("v", "me", good, False, True), ("v", "me", good, True, False), ("", "me", good, True, True),
                    ("v", "", good, True, True), ("v", "me", None, True, True)):
        with pytest.raises(clones.CloneError):
            clones.create(*refused)
    assert clones.list_all() == []


def test_saved_voice_is_private_trimmed_and_listed_first(ready, tmp_path):
    voice = clones.create(" صوتي ", "شريف", record(tmp_path / "a.wav"), True, True)
    home = clones.folder() / voice
    assert sys.platform == "win32" or (home.stat().st_mode & 0o777) == 0o700  # Windows keeps this folder private itself
    with wave.open(str(home / "voice.wav")) as saved:
        assert 5.5 < saved.getnframes() / 24000 < 6.6
    assert clones.sample(voice)["text"] == clones.CONSENT
    assert ui.voice_choices()[0] == ("صوتي (صوت منسوخ)", voice) and ui.valid_voice(voice) == voice


@pytest.mark.parametrize("bad", [{"seconds": 2}, {"seconds": 20}, {"level": 0.003, "noise": 0.0005}, {"level": 5}, {"noise": 0.25}])
def test_poor_recordings_are_refused(ready, tmp_path, bad):
    with pytest.raises(clones.CloneError):
        clones.create("v", "me", record(tmp_path / "a.wav", **bad), True, True)
    assert clones.list_all() == []


def test_delete_removes_every_trace(ready, tmp_path, monkeypatch):
    class Engine(voices.VoiceEngine):
        voices, default_voice = voices.VoiceTutEngine.voices, "Ahmed"

        def speak(self, text, voice, steps):
            return np.full(24000, 0.3, np.float32)
    monkeypatch.setattr(voices, "_engine", Engine())
    voice = clones.create("v", "me", record(tmp_path / "a.wav"), True, True)
    producer._speak("أهلا", voice, voices.FAST)
    assert list(clones.cache_folder(voice).iterdir())
    ui.delete_clone(voice, voice)
    assert not [p for p in paths.data_dir().rglob("*") if voice in str(p)]
    assert ui.valid_voice(voice) == "Ahmed"


def test_only_own_voices_can_be_deleted(ready):
    for name in ("Ahmed", "../..", "my-../../x", None):
        with pytest.raises(clones.CloneError):
            clones.delete(name)


def test_fast_recording_reuses_an_existing_better_one(ready, monkeypatch):
    asked = []

    class Engine(voices.VoiceEngine):
        def speak(self, text, voice, steps):
            asked.append(steps)
            return np.full(24000, 0.3, np.float32)
    monkeypatch.setattr(voices, "_engine", Engine())
    producer._speak("a", "Ahmed", voices.FAST)
    producer._speak("a", "Ahmed", voices.FAST)
    producer._speak("a", "Ahmed", voices.BEST)
    producer._speak("a", "Ahmed", voices.FAST)
    assert asked == [voices.FAST, voices.BEST]
