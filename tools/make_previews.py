"""Draws the three style pictures shown on the main page, using the real video styles."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from masri.script.scenes import Line, Scene
from masri.video.producer import Context
from masri.video.styles import STYLES

OUT = ROOT / "masri" / "assets" / "previews"


def landscape(path):
    W, H = 1600, 900
    top, bottom = np.array([64, 120, 170]), np.array([250, 205, 150])
    sky = np.linspace(0, 1, H)[:, None, None] * (bottom - top) + top
    image = Image.fromarray(np.broadcast_to(sky, (H, W, 3)).astype(np.uint8).copy())
    d = ImageDraw.Draw(image)
    d.ellipse((1080, 250, 1260, 430), fill=(255, 240, 200))
    for base, color, k in ((560, (120, 125, 140), 1.3), (660, (70, 95, 105), 2.1), (760, (35, 62, 66), 3.0)):
        x = np.arange(0, W + 20, 20)
        y = base - 70 * np.sin(x / W * 6.28 * k + base) - 25 * np.sin(x / 90)
        d.polygon([(0, H), *zip(x.tolist(), y.tolist()), (W, H)], fill=color)
    image.filter(ImageFilter.GaussianBlur(1)).save(path)


picture = OUT / "sample.png"
landscape(picture)
text = "النهارده عندنا فكرة جديدة هنشرحها ببساطة."
for style, name in (("Whiteboard", "whiteboard"), ("Stickman", "stickman"), ("شرح بالصور", "pictures")):
    scene = Scene([Line(text, 0, 4)], 0, 4.5)
    ctx = Context((1280, 720), images=[picture], levels=np.full(200, 0.6))
    STYLES[style](scene, 1, ctx).frame(3.1).resize((640, 360), Image.Resampling.LANCZOS).save(
        OUT / f"{name}.jpg", quality=88)
picture.unlink()
