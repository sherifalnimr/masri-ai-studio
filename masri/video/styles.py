"""The three video styles. Each paints one scene, one frame at a time."""
import math
import re

from PIL import Image, ImageDraw, ImageFilter, ImageOps

from masri.vendor.stickman_studio.assets import AssetLibrary
from masri.vendor.stickman_studio.stickman import StickmanRenderer

from . import text as typo

INK = (28, 32, 44)
ACCENTS = [(214, 64, 69), (33, 110, 190), (20, 135, 105), (190, 110, 20)]

# Only everyday objects, and only when the word itself is in the text.
ICONS = [
    ("lightbulb", "فكرة فكره الفكرة افكار أفكار اختراع"),
    ("book", "كتاب الكتاب كتب مذاكرة درس الدرس تعليم مدرسة المدرسة"),
    ("clock", "ساعة الساعة وقت الوقت دقيقة زمان"),
    ("laptop", "كمبيوتر الكمبيوتر لابتوب برمجة برنامج انترنت الإنترنت"),
    ("phone", "موبايل الموبايل تليفون التليفون"),
    ("money", "فلوس الفلوس جنيه مرتب ميزانية"),
    ("house", "بيت البيت منزل"),
    ("tree", "شجرة شجر الشجر نبات النبات زراعة"),
    ("car", "عربية العربية سيارة السيارة"),
    ("heart", "قلب القلب صحة الصحة"),
]
# Scenes on sacred subjects never get automatic pictures.
SACRED = re.compile(r"(الله|اللهم|ربنا|الرب|القرآن|قرآن|النبي|نبي|رسول|الأنبياء|الملائكة|جبريل|العرش|الجنة|الإنجيل|المسيح|الخلق|الإسلام)")


def icon_for(text):
    if SACRED.search(text):
        return None
    words = set(re.findall(r"\w+", text))
    return next((name for name, keys in ICONS if words & set(keys.split())), None)


def ease(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


class Writing:
    """Wrapped text revealed from right to left in time with the narration."""

    def __init__(self, scene, box, name, largest, smallest, color, weight=600, align="center"):
        self.scene, self.color = scene, color
        x, y, w, h = box
        self.face, self.lines, self.step = typo.fit(scene.text, name, w, h, largest, smallest, weight)
        self.rows, letters = [], 0
        top = y + (h - self.step * len(self.lines)) / 2
        self.total = max(1, sum(len(line) for line in self.lines))
        for n, line in enumerate(self.lines):
            mask = self.face.mask(line)
            left = x + (w - mask.width) / 2 if align == "center" else x + w - mask.width
            row_y = top + n * self.step + (self.step - mask.height) / 2
            self.rows.append((mask, int(left), int(row_y), letters, len(line)))
            letters += len(line)

    def spoken(self, seconds):
        """How much of the scene's text has been said, 0 to 1, from the real line times."""
        done, total = 0.0, max(1, sum(len(line.text) for line in self.scene.lines))
        for line in self.scene.lines:
            length = max(0.01, line.end - line.start)
            done += len(line.text) * min(1, max(0, (seconds - line.start + 0.15) / length))
        return min(1.0, done / total)

    def paint(self, image, progress):
        """Draws the revealed part and returns the pen position, or None when finished."""
        count, pen = progress * self.total, None
        for mask, x, y, before, length in self.rows:
            shown = min(1.0, (count - before) / max(1, length))
            if shown <= 0:
                break
            cut = int(mask.width * (1 - shown))
            image.paste(self.color, (x + cut, y), mask.crop((cut, 0, mask.width, mask.height)))
            if shown < 1:
                pen = (x + cut, int(y + mask.height * 0.62))
        return pen


def level_at(ctx, seconds):
    n = int(seconds * ctx.fps)
    return float(ctx.levels[min(max(n, 0), len(ctx.levels) - 1)]) if len(ctx.levels) else 0.0


class Whiteboard:
    def __init__(self, scene, index, ctx):
        W, H = ctx.size
        self.s, self.ctx, self.scene = H / 1080, ctx, scene
        s = self.s
        self.color = ACCENTS[index % len(ACCENTS)]
        self.base = Image.new("RGB", ctx.size, (252, 252, 250))
        d = ImageDraw.Draw(self.base)
        d.rounded_rectangle((26 * s, 26 * s, W - 26 * s, H - 26 * s), 26 * s, outline=(190, 194, 202), width=max(2, int(9 * s)))
        icon = icon_for(scene.text)
        self.icon = None
        top = 130 * s
        if icon:
            side = int(250 * s)
            sheet = Image.new("RGBA", (side * 2, side * 2), (0, 0, 0, 0))
            AssetLibrary(StickmanRenderer("s1_rsa_whiteboard").params).__getattribute__(f"_draw_{icon}")(
                ImageDraw.Draw(sheet), side // 2, side // 2, side, side)
            bounds = sheet.getbbox()
            self.icon = sheet.crop(bounds)
            self.icon_at = (int((W - self.icon.width) / 2), int(95 * s))
            top = 95 * s + self.icon.height + 30 * s
        self.writing = Writing(scene, (170 * s, top, W - 340 * s, H - top - 170 * s), typo.HAND, 104 * s, 40 * s, INK)
        last = self.writing.rows[-1]
        self.line = (last[1] + last[0].width, last[1], min(H - 75 * s, last[2] + last[0].height + 14 * s))

    def frame(self, seconds):
        image, s = self.base.copy(), self.s
        since = seconds - self.scene.start
        if self.icon:  # drawn from top to bottom
            shown = ease(since / 1.1)
            if shown > 0:
                part = self.icon.crop((0, 0, self.icon.width, max(1, int(self.icon.height * shown))))
                image.paste(part, self.icon_at, part)
        progress = self.writing.spoken(seconds)
        pen = self.writing.paint(image, progress)
        d = ImageDraw.Draw(image)
        if progress >= 1:
            right, left, y = self.line
            t = ease((seconds - self.scene.lines[-1].end + 0.15) / 0.35)
            points = [(right - (right - left) * t * k / 24, y + math.sin(k / 24 * math.pi * 3) * 4 * s) for k in range(25)]
            d.line(points, fill=self.color, width=max(3, int(9 * s)), joint="curve")
        if pen:
            x, y = pen
            u = 1.0 * s
            # The pen leans over the empty side so it never covers what is written.
            body = [(x, y), (x - 20 * u, y + 34 * u), (x - 118 * u, y + 176 * u), (x - 152 * u, y + 152 * u), (x - 48 * u, y + 12 * u)]
            d.polygon(body, fill=self.color)
            d.polygon([body[0], body[1], body[4]], fill=INK)
            d.line(body + [body[0]], fill=INK, width=max(2, int(4 * s)), joint="curve")
        return image


class Stickman:
    POSES = ["TALK", "PRESENT", "POINT_RIGHT", "THINK", "PRESENT_GESTURE", "POINT_UP"]

    def __init__(self, scene, index, ctx):
        W, H = ctx.size
        s = self.s = H / 1080
        self.ctx, self.scene, self.index = ctx, scene, index
        self.man = StickmanRenderer("s1_rsa_whiteboard")
        self.scale = 3.1 * s
        self.base = Image.new("RGB", ctx.size, (247, 244, 236))
        d = ImageDraw.Draw(self.base)
        self.floor = 930 * s
        d.rectangle((0, self.floor, W, H), fill=(232, 226, 212))
        d.line((0, self.floor, W, self.floor), fill=INK, width=max(2, int(5 * s)))
        board = (640 * s, 120 * s, W - 90 * s, 800 * s)
        d.rounded_rectangle([v + 10 * s for v in board], 24 * s, fill=(222, 216, 202))
        d.rounded_rectangle(board, 24 * s, fill=(255, 255, 255), outline=INK, width=max(3, int(7 * s)))
        for x in (board[0] + 170 * s, board[2] - 170 * s):
            d.line((x, board[3], x, self.floor), fill=INK, width=max(3, int(9 * s)))
        d.rounded_rectangle((board[0] + 60 * s, board[1] + 48 * s, board[2] - 60 * s, board[1] + 58 * s), 5 * s,
                            fill=ACCENTS[index % len(ACCENTS)])
        self.writing = Writing(scene, (board[0] + 70 * s, board[1] + 85 * s, board[2] - board[0] - 140 * s, 570 * s),
                               typo.HAND, 84 * s, 34 * s, INK)

    def frame(self, seconds):
        image = self.base.copy()
        self.writing.paint(image, self.writing.spoken(seconds))
        since = seconds - self.scene.start
        number = int(since // 2.6)
        pose = self.POSES[(self.index * 2 + number) % len(self.POSES)]
        joints = self.man.get_animated_joints(pose, (since % 2.6) / 2.6, time_sec=seconds, scale=self.scale)
        level = level_at(self.ctx, seconds)
        box = (0, int(150 * self.s), int(640 * self.s), int(1010 * self.s))
        layer = image.crop(box).convert("RGBA")
        feet = max(joints["l_foot"][1], joints["r_foot"][1])
        self.man.render_character_on_frame(
            layer, int(330 * self.s), int(self.floor + 22 * self.s - feet) - box[1], pose=pose, scale=self.scale,
            joints_override=joints, time_sec=seconds, speaking=level > 0.08, mouth_openness=level,
            emotion_override="happy" if self.index == 0 and number == 0 else None, facing="right")
        image.paste(layer.convert("RGB"), box[:2])
        return image


class Pictures:
    def __init__(self, scene, index, ctx):
        W, H = ctx.size
        self.s, self.ctx, self.scene, self.index = H / 1080, ctx, scene, index
        source = ctx.images[index % len(ctx.images)]
        with Image.open(source) as opened:
            picture = ImageOps.exif_transpose(opened).convert("RGB")
        self.whole = None
        if 0.75 < (picture.width / picture.height) / (W / H) < 1.5:
            self.big = ImageOps.fit(picture, (int(W * 1.12), int(H * 1.12)), Image.Resampling.LANCZOS)
        else:  # tall or very wide pictures are shown whole over a blurred copy
            self.big = ImageOps.fit(picture, (int(W * 1.12) // 8, int(H * 1.12) // 8)).filter(
                ImageFilter.GaussianBlur(6)).resize((int(W * 1.12), int(H * 1.12)), Image.Resampling.BICUBIC)
            self.big = self.big.point(lambda v: int(v * 0.6))
            self.whole = ImageOps.contain(picture, (int(W * 0.9), int(H * 0.74)), Image.Resampling.LANCZOS)
        self.captions = []
        for line in scene.lines:
            face, rows, step = typo.fit(line.text, typo.UI, W * 0.82, 190 * self.s, 58 * self.s, 32 * self.s, 700)
            self.captions.append((line, [face.mask(r) for r in rows], step))
        self.shade = Image.new("L", (1, H))
        for y in range(H):
            self.shade.putpixel((0, y), int(205 * ease((y / H - 0.62) / 0.3)))
        self.shade = self.shade.resize((W, H))

    def frame(self, seconds):
        W, H = self.ctx.size
        t = ease((seconds - self.scene.start) / max(0.1, self.scene.end - self.scene.start))
        t = t if self.index % 2 == 0 else 1 - t
        zoom = 1 + 0.12 * (1 - t)
        w, h = W * zoom, H * zoom
        x, y = (self.big.width - w) * (0.5 + 0.5 * (t - 0.5)), (self.big.height - h) / 2
        x, y = min(max(0, x), max(0, self.big.width - w)), max(0, y)
        image = self.big.resize((W, H), Image.Resampling.BILINEAR, box=(x, y, min(x + w, self.big.width), min(y + h, self.big.height)))
        if self.whole:
            image.paste(self.whole, ((W - self.whole.width) // 2, int(40 * self.s)))
        image.paste((8, 10, 16), (0, 0), self.shade)
        for line, masks, step in self.captions:
            if line.start - 0.05 <= seconds < line.end + 0.3:
                top = H - 70 * self.s - step * len(masks)
                for n, mask in enumerate(masks):
                    image.paste((255, 255, 255), (int((W - mask.width) / 2), int(top + n * step)), mask)
        return image


STYLES = {"Whiteboard": Whiteboard, "Stickman": Stickman, "شرح بالصور": Pictures}
