"""Arabic text drawing: joined letters, right to left, mixed with English and numbers.

Uses HarfBuzz directly so the result is the same on every computer.
"""
import io
import re
from functools import lru_cache
from pathlib import Path

import freetype
import numpy as np
import uharfbuzz as hb
from PIL import Image

FONTS = Path(__file__).resolve().parents[1] / "assets" / "fonts"
UI = "Cairo.ttf"
HAND = "PlaypenSansArabic.ttf"
_LTR = re.compile(r"[A-Za-z0-9٠-٩](?:[A-Za-z0-9٠-٩ .,:/%+\-_@&'$€]*[A-Za-z0-9٠-٩%])?")


class Font:
    def __init__(self, name, size, weight):
        path = str(FONTS / name)
        self.face = freetype.Face(io.BytesIO(Path(path).read_bytes()))  # it cannot open Arabic folder names on Windows
        self.face.set_pixel_sizes(0, size)
        axes = [a.tag for a in self.face.get_variation_info().axes]
        self.face.set_var_design_coords([weight if a == "wght" else 0 for a in axes])
        self.hb = hb.Font(hb.Face(hb.Blob.from_file_path(path)))
        self.hb.scale = (size * 64, size * 64)
        self.hb.set_variations({"wght": weight})
        self.ascent = self.face.size.ascender / 64
        self.descent = -self.face.size.descender / 64
        self.glyphs = {}

    def _runs(self, text):
        position = 0
        for match in _LTR.finditer(text):
            if match.start() > position:
                yield text[position:match.start()], "rtl"
            yield match.group(), "ltr"
            position = match.end()
        if position < len(text):
            yield text[position:], "rtl"

    @lru_cache(maxsize=4096)
    def shape(self, text):
        """Glyphs as (id, x, y) with x measured from the left, and the total width."""
        runs = []
        for part, direction in self._runs(text):
            buffer = hb.Buffer()
            buffer.add_str(part)
            buffer.direction = direction
            buffer.script = "Arab" if direction == "rtl" else "Latn"
            hb.shape(self.hb, buffer)
            glyphs, x = [], 0
            for info, pos in zip(buffer.glyph_infos, buffer.glyph_positions):
                glyphs.append((info.codepoint, x + pos.x_offset, pos.y_offset))
                x += pos.x_advance
            runs.append((glyphs, x))
        placed, x = [], 0
        for glyphs, width in reversed(runs):  # first run ends up on the right
            placed += [(g, (x + gx) / 64, gy / 64) for g, gx, gy in glyphs]
            x += width
        return placed, x / 64

    def width(self, text):
        return self.shape(text)[1]

    def _glyph(self, index):
        if index not in self.glyphs:
            self.face.load_glyph(index, freetype.FT_LOAD_RENDER | freetype.FT_LOAD_NO_HINTING)
            slot = self.face.glyph
            bitmap = slot.bitmap
            pixels = np.array(bitmap.buffer, dtype=np.uint8).reshape(bitmap.rows, bitmap.pitch)[:, :bitmap.width]
            self.glyphs[index] = (pixels, slot.bitmap_left, slot.bitmap_top)
        return self.glyphs[index]

    def mask(self, text, pad=6):
        """One line of text as a greyscale mask. The baseline is at pad + ascent."""
        glyphs, width = self.shape(text)
        height = int(self.ascent + self.descent) + 2 * pad
        out = np.zeros((height, int(width) + 2 * pad + 4), dtype=np.uint8)
        for index, x, y in glyphs:
            pixels, left, top = self._glyph(index)
            if not pixels.size:
                continue
            px, py = round(pad + x + left), round(pad + self.ascent - y - top)
            x0, y0 = max(px, 0), max(py, 0)
            x1, y1 = min(px + pixels.shape[1], out.shape[1]), min(py + pixels.shape[0], out.shape[0])
            if x1 > x0 and y1 > y0:
                area = out[y0:y1, x0:x1]
                np.maximum(area, pixels[y0 - py:y1 - py, x0 - px:x1 - px], out=area)
        return Image.fromarray(out)


@lru_cache(maxsize=64)
def font(name, size, weight=600):
    return Font(name, int(size), weight)


def wrap(text, face, width):
    lines, current = [], ""
    for word in text.split():
        trial = f"{current} {word}".strip()
        if current and face.width(trial) > width:
            lines.append(current)
            current = word
        else:
            current = trial
    return lines + [current] if current else lines


def fit(text, name, width, height, largest, smallest, weight=600, spacing=1.5):
    """The largest font size at which the wrapped text fits the box."""
    for size in range(int(largest), int(smallest) - 1, -2):
        face = font(name, size, weight)
        lines = wrap(text, face, width)
        if len(lines) * size * spacing <= height and all(face.width(line) <= width for line in lines):
            break
    return face, lines, size * spacing
