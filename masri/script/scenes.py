"""Splits a script into spoken lines and scenes. The words are never changed."""
import re
from dataclasses import dataclass, field

MAX_LINE = 110
MAX_SCENE = 190


@dataclass
class Line:
    text: str
    start: float = 0.0   # seconds, set from the real audio
    end: float = 0.0


@dataclass
class Scene:
    lines: list = field(default_factory=list)
    start: float = 0.0
    end: float = 0.0

    @property
    def text(self):
        return " ".join(line.text for line in self.lines)


def _wrap(sentence, limit):
    """Break an over-long sentence at commas, or between words if there are none."""
    parts, current = [], ""
    for piece in re.split(r"(?<=[،,؛;:])\s+", sentence):
        while len(piece) > limit:
            cut = piece.rfind(" ", 0, limit)
            cut = cut if cut > 0 else limit
            if current:
                parts.append(current)
                current = ""
            parts.append(piece[:cut].strip())
            piece = piece[cut:].strip()
        if current and len(current) + len(piece) + 1 > limit:
            parts.append(current)
            current = piece
        else:
            current = f"{current} {piece}".strip()
    if current:
        parts.append(current)
    return parts


def split_lines(text):
    lines = []
    for paragraph in text.splitlines():
        paragraph = re.sub(r"\s+", " ", paragraph).strip()
        # A stop inside a number (3.5) or web address does not end a sentence.
        for sentence in re.split(r"(?<=[.؟?!…])\s+", paragraph):
            if re.search(r"\w", sentence):
                lines.extend(_wrap(sentence.strip(), MAX_LINE))
    return lines


def split_scenes(text):
    scenes = []
    for line in split_lines(text):
        if scenes and len(scenes[-1].text) + len(line) < MAX_SCENE and len(scenes[-1].lines) < 3:
            scenes[-1].lines.append(Line(line))
        else:
            scenes.append(Scene([Line(line)]))
    return scenes


def _stamp(seconds):
    ms = max(0, round(seconds * 1000))
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def to_srt(scenes):
    lines = [line for scene in scenes for line in scene.lines]
    return "".join(
        f"{n}\n{_stamp(line.start)} --> {_stamp(line.end)}\n{line.text}\n\n"
        for n, line in enumerate(lines, 1)
    )
