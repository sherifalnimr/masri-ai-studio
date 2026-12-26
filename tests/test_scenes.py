import re

from masri.script.scenes import MAX_LINE, split_lines, split_scenes, to_srt


def test_no_word_is_lost_or_changed():
    text = "أول جملة. تاني جملة؟\n\nسعره 3.5 جنيه، والـ meeting الساعة 3:30! " + "كلمة " * 90
    joined = "".join(s.text for s in split_scenes(text))
    assert re.sub(r"\s", "", joined) == re.sub(r"\s", "", text)
    assert all(len(line) <= MAX_LINE for line in split_lines(text))
    assert any("3.5" in line for line in split_lines(text))


def test_empty_script_has_no_scenes():
    assert split_scenes(" \n … \n") == []


def test_srt_format():
    scenes = split_scenes("أهلا.")
    scenes[0].lines[0].start, scenes[0].lines[0].end = 1.5, 3661.25
    assert to_srt(scenes) == "1\n00:00:01,500 --> 01:01:01,250\nأهلا.\n\n"
