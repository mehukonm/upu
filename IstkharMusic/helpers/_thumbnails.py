# ==============================================================================
# _thumbnails.py - Thumbnails
# ==============================================================================
# Generates the glowing "Now Playing" player card using PIL:
#   - left  : song artwork in a rounded square with a glowing border
#   - right : glass panel with title, progress bar, times and player buttons
#   - behind: dark background with glowing silk waves
#
# The accent colour CHANGES with every new song (it rotates through PALETTE),
# so two songs in a row never look the same.
# Runs in a separate thread so it doesn't block the main asyncio loop.
# ==============================================================================

import itertools
import math
import os
import re
import asyncio
import aiohttp
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from IstkharMusic import config
from IstkharMusic.helpers import Track

W, H = 1280, 720
SS = 2  # supersampling for the shapes/icons (smooth edges)

# ---- accent colours: song badalte hi agla colour -----------------------------
PALETTE = [
    ("red",    (255, 28, 44)),
    ("blue",   (40, 120, 255)),
    ("green",  (30, 210, 120)),
    ("purple", (160, 70, 255)),
    ("orange", (255, 128, 20)),
    ("cyan",   (0, 206, 232)),
    ("pink",   (255, 52, 160)),
    ("gold",   (255, 196, 20)),
]
_color_counter = itertools.count()

# ---- layout (1280x720) --------------------------------------------------------
CARD = (92, 106, 580, 594)            # left glowing card (outer)
ART_PAD = 8
ART_R = 34

PANEL = (574, 176, 1233, 578)         # right glass panel
PANEL_R = 46

TITLE_X = 652
TITLE_ZONE = (198, 336)               # y range where the title lives
TITLE_MAX_W = 540
TITLE_SIZE = 46
TITLE_LINE_H = 56

BAR_X0, BAR_X1, BAR_Y = 651, 1193, 370
BAR_FILL = 0.34                       # how much of the bar is "played" (decor)
TIME_Y = 402

BTN_Y = 491
BTN_XS = [674, 796, 929, 1059, 1171]  # shuffle, prev, play, next, repeat
BTN_R, PLAY_R = 42, 55


# ---- small helpers --------------------------------------------------------------
def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def trim_to_width(text: str, font: ImageFont.FreeTypeFont, max_w: int) -> str:
    ellipsis = "…"
    if font.getlength(text) <= max_w:
        return text
    for i in range(len(text) - 1, 0, -1):
        if font.getlength(text[:i] + ellipsis) <= max_w:
            return text[:i] + ellipsis
    return ellipsis


def wrap_title(text: str, font: ImageFont.FreeTypeFont, max_w: int, max_lines: int = 2):
    words = text.split()
    lines, cur = [], ""
    for w in words:
        test = f"{cur} {w}".strip()
        if font.getlength(test) <= max_w:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        rest = " ".join(lines[max_lines - 1:])
        lines = lines[:max_lines - 1] + [rest]
    return [trim_to_width(l, font, max_w) for l in lines] or [""]


def _blur_layer(layer: Image.Image, radius: float) -> Image.Image:
    return layer.filter(ImageFilter.GaussianBlur(radius))


def _rr_layer(box, radius, fill=None, outline=None, width=0, size=(W, H)):
    """Rounded rectangle on a transparent W*H layer (drawn at SS x, smooth)."""
    big = Image.new("RGBA", (size[0] * SS, size[1] * SS), (0, 0, 0, 0))
    ImageDraw.Draw(big).rounded_rectangle(
        [v * SS for v in box], radius * SS, fill=fill, outline=outline, width=width * SS)
    return big.resize(size, Image.LANCZOS)


class Thumbnail:
    def __init__(self):
        base = os.path.dirname(os.path.abspath(__file__))
        try:
            self.title_font = ImageFont.truetype(os.path.join(base, "Raleway-Bold.ttf"), TITLE_SIZE)
            self.time_font = ImageFont.truetype(os.path.join(base, "Inter-Light.ttf"), 23)
        except OSError:
            self.title_font = self.time_font = ImageFont.load_default()

    async def save_thumb(self, output_path: str, url: str) -> str:
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as resp:
                with open(output_path, "wb") as f:
                    f.write(await resp.read())
            return output_path

    async def generate(self, song: Track, size=(W, H)) -> str:
        try:
            thumb_url = getattr(song, "thumbnail", "")
            if not thumb_url:
                if re.fullmatch(r"[A-Za-z0-9_-]{11}", song.id):
                    thumb_url = f"https://i.ytimg.com/vi/{song.id}/hqdefault.jpg"
                else:
                    return config.DEFAULT_THUMB

            # har naye gaane ke liye agla colour
            idx = next(_color_counter) % len(PALETTE)

            safe_id = re.sub(r'[^a-zA-Z0-9_-]', '_', song.id)[:40]
            temp = f"cache/temp_{safe_id}.jpg"
            output = f"cache/{safe_id}_glass_{PALETTE[idx][0]}.png"
            if os.path.exists(output):
                return output

            # Download thumbnail (async operation)
            await self.save_thumb(temp, thumb_url)

            return await asyncio.get_event_loop().run_in_executor(
                None, self._generate_sync, temp, output, song, PALETTE[idx][1], size
            )
        except Exception:
            return config.DEFAULT_THUMB

    # ------------------------------------------------------------------ drawing
    def _background(self, accent) -> Image.Image:
        dark = mix((4, 0, 2), accent, 0.07)
        bg = Image.new("RGBA", (W, H), dark + (255,))

        # silk waves: wide soft ribbons + thin bright edges
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        edge = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd, ed = ImageDraw.Draw(glow), ImageDraw.Draw(edge)

        def curve(y0, amp, freq, phase, slope):
            return [(x, y0 + amp * math.sin(x * freq + phase) + slope * x) for x in range(-20, W + 40, 8)]

        ribbons = [
            # (top y0, bottom y0, amp, freq, phase, slope, alpha)
            (60, 150, 60, 0.0055, 0.4, -0.10, 170),
            (-30, 40, 50, 0.0048, 1.6, 0.05, 150),
            (590, 690, 55, 0.0050, 2.4, -0.32, 170),
            (640, 720, 40, 0.0060, 0.9, -0.14, 90),
        ]
        a_light = mix(accent, (255, 255, 255), 0.35)
        for t, b, amp, fr, ph, sl, al in ribbons:
            top = curve(t, amp, fr, ph, sl)
            bot = curve(b, amp * 0.8, fr * 1.1, ph + 0.5, sl)
            gd.polygon(top + bot[::-1], fill=accent + (al,))
            ed.line(top, fill=a_light + (230,), width=2)
            ed.line(bot, fill=accent + (160,), width=1)

        bg = Image.alpha_composite(bg, _blur_layer(glow, 26))
        bg = Image.alpha_composite(bg, _blur_layer(edge, 5))
        bg = Image.alpha_composite(bg, edge)

        # dark vignette so the card/panel pop
        vig = Image.new("L", (W, H), 0)
        ImageDraw.Draw(vig).ellipse((-W * 0.15, -H * 0.25, W * 1.15, H * 1.25), fill=255)
        vig = vig.filter(ImageFilter.GaussianBlur(140))
        shade = Image.new("RGBA", (W, H), (0, 0, 0, 120))
        shade.putalpha(Image.eval(vig, lambda v: int(120 * (255 - v) / 255)))
        return Image.alpha_composite(bg, shade)

    def _artwork(self, temp: str) -> Image.Image:
        with Image.open(temp) as im:
            im = im.convert("RGB")
        w, h = im.size
        # YouTube hqdefault (4:3) has black bars on top/bottom -> cut them
        if 1.28 <= w / h <= 1.38:
            nh = int(w * 9 / 16)
            top = (h - nh) // 2
            im = im.crop((0, top, w, top + nh))
            w, h = im.size
        s = min(w, h)
        im = im.crop(((w - s) // 2, (h - s) // 2, (w - s) // 2 + s, (h - s) // 2 + s))
        side = CARD[2] - CARD[0] - ART_PAD * 2
        return im.resize((side, side), Image.LANCZOS).convert("RGBA")

    def _note(self, d, x, y, size, color):
        """Single eighth note (note head centre = x, y in 1x coords) drawn on an SS canvas."""
        k = SS
        r = size * 0.36
        d.ellipse(((x - r * 1.25) * k, (y - r * 0.85) * k, (x + r * 1.25) * k, (y + r * 0.85) * k), fill=color)
        sx = x + r * 1.15
        d.rectangle(((sx - size * 0.05) * k, (y - size * 1.7) * k, (sx + size * 0.05) * k, y * k), fill=color)
        d.polygon([((sx) * k, (y - size * 1.7) * k), ((sx + size * 0.75) * k, (y - size * 1.2) * k),
                   ((sx + size * 0.55) * k, (y - size * 0.75) * k), ((sx) * k, (y - size * 1.1) * k)], fill=color)

    def _icon(self, d, kind, cx, cy, color):
        c, k = color, SS
        def P(x, y):
            return ((cx + x) * k, (cy + y) * k)
        def line(pts, w=3):
            d.line([P(*p) for p in pts], fill=c, width=int(w * k), joint="curve")
        def tri(pts):
            d.polygon([P(*p) for p in pts], fill=c)
        if kind == "play":
            tri([(-11, -17), (-11, 17), (17, 0)])
        elif kind == "prev":
            tri([(14, -14), (14, 14), (-6, 0)])
            d.rounded_rectangle([P(-16, -14), P(-11, 14)], 2 * k, fill=c)
        elif kind == "next":
            tri([(-14, -14), (-14, 14), (6, 0)])
            d.rounded_rectangle([P(11, -14), P(16, 14)], 2 * k, fill=c)
        elif kind == "shuffle":
            line([(-17, -9), (-8, -9), (8, 9), (13, 9)])
            line([(-17, 9), (-8, 9), (-3, 3)])
            line([(3, -3), (8, -9), (13, -9)])
            tri([(12, 4), (12, 14), (20, 9)])
            tri([(12, -14), (12, -4), (20, -9)])
        elif kind == "repeat":
            line([(-17, 3), (-17, -8), (9, -8)])
            line([(17, -3), (17, 8), (-9, 8)])
            tri([(8, -14), (8, -2), (18, -8)])
            tri([(-8, 14), (-8, 2), (-18, 8)])

    def _generate_sync(self, temp: str, output: str, song: Track, accent, size=(W, H)) -> str:
        try:
            light = mix(accent, (255, 255, 255), 0.45)
            soft = mix(accent, (255, 255, 255), 0.75)

            bg = self._background(accent)

            # ---------------- right glass panel ----------------
            px0, py0, px1, py1 = PANEL
            # glow behind panel
            g = _rr_layer(PANEL, PANEL_R, outline=accent + (255,), width=5)
            gb = _blur_layer(g, 14)
            bg = Image.alpha_composite(Image.alpha_composite(bg, gb), gb)
            # frosted fill: blur what is behind + tint with the accent
            region = bg.crop(PANEL).filter(ImageFilter.GaussianBlur(8))
            tint = Image.new("RGBA", region.size, mix((10, 0, 4), accent, 0.30) + (150,))
            region = Image.alpha_composite(region, tint)
            pmask = _rr_layer((0, 0, px1 - px0, py1 - py0), PANEL_R, fill=(255, 255, 255, 255),
                              size=(px1 - px0, py1 - py0)).split()[3]
            bg.paste(region, (px0, py0), pmask)
            bg = Image.alpha_composite(bg, _rr_layer(PANEL, PANEL_R, outline=light + (200,), width=2))

            # ---------------- left card with artwork ----------------
            g = _rr_layer(CARD, 52, outline=accent + (255,), width=7)
            gb = _blur_layer(g, 16)
            bg = Image.alpha_composite(Image.alpha_composite(bg, gb), gb)
            card_fill = _rr_layer(CARD, 52, fill=mix((8, 0, 3), accent, 0.12) + (255,))
            bg = Image.alpha_composite(bg, card_fill)

            art = self._artwork(temp)
            side = art.size[0]
            am = _rr_layer((0, 0, side, side), ART_R, fill=(255, 255, 255, 255), size=(side, side)).split()[3]
            bg.paste(art, (CARD[0] + ART_PAD, CARD[1] + ART_PAD), am)
            bg = Image.alpha_composite(bg, _rr_layer(CARD, 52, outline=light + (255,), width=3))

            # ---------------- UI shapes (supersampled) ----------------
            ui = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
            ud = ImageDraw.Draw(ui)
            glow_ui = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
            gd = ImageDraw.Draw(glow_ui)

            # progress bar: track + gradient fill + knob
            bw = 5 * SS
            ud.line([(BAR_X0 * SS, BAR_Y * SS), (BAR_X1 * SS, BAR_Y * SS)],
                    fill=(255, 255, 255, 70), width=bw)
            kx = BAR_X0 + (BAR_X1 - BAR_X0) * BAR_FILL
            steps = int((kx - BAR_X0) * SS)
            for i in range(steps):
                col = mix(accent, soft, (i / (steps * 2.2)))
                x = BAR_X0 * SS + i
                ud.line([(x, BAR_Y * SS), (x + 1, BAR_Y * SS)], fill=col + (255,), width=bw)
            # right part of the track fades from accent to light
            for i in range(int((BAR_X1 - kx) * SS)):
                col = mix(soft, light, i / max(1, (BAR_X1 - kx) * SS))
                x = kx * SS + i
                ud.line([(x, BAR_Y * SS), (x + 1, BAR_Y * SS)], fill=col + (90,), width=bw)
            gd.ellipse([(kx - 13) * SS, (BAR_Y - 13) * SS, (kx + 13) * SS, (BAR_Y + 13) * SS],
                       fill=accent + (255,))
            ud.ellipse([(kx - 10) * SS, (BAR_Y - 10) * SS, (kx + 10) * SS, (BAR_Y + 10) * SS],
                       fill=(255, 255, 255, 255))

            # buttons
            kinds = ["shuffle", "prev", "play", "next", "repeat"]
            for kind, cx in zip(kinds, BTN_XS):
                r = PLAY_R if kind == "play" else BTN_R
                box = [(cx - r) * SS, (BTN_Y - r) * SS, (cx + r) * SS, (BTN_Y + r) * SS]
                if kind == "play":
                    gd.ellipse(box, outline=accent + (255,), width=8 * SS)
                    ud.ellipse(box, fill=mix((10, 0, 4), accent, 0.22) + (235,))
                    ud.ellipse(box, outline=light + (255,), width=4 * SS)
                else:
                    ud.ellipse(box, fill=mix((10, 0, 4), accent, 0.18) + (170,))
                    ud.ellipse(box, outline=(255, 255, 255, 45), width=2 * SS)
                self._icon(ud, kind, cx, BTN_Y, (255, 255, 255, 255))

            # music notes (top right, decor)
            self._note(gd, 1196, 150, 30, accent + (255,))
            self._note(ud, 1196, 150, 30, mix(accent, (255, 255, 255), 0.1) + (230,))
            self._note(gd, 1118, 112, 20, accent + (255,))
            self._note(ud, 1118, 112, 20, mix(accent, (255, 255, 255), 0.1) + (190,))

            glow_small = glow_ui.resize((W, H), Image.LANCZOS)
            ui_small = ui.resize((W, H), Image.LANCZOS)
            bg = Image.alpha_composite(bg, _blur_layer(glow_small, 10))
            bg = Image.alpha_composite(bg, ui_small)

            # ---------------- text ----------------
            clean_title = re.sub(r"\W+", " ", song.title).title().strip() or "Now Playing"
            lines = wrap_title(clean_title, self.title_font, TITLE_MAX_W, 2)
            block = len(lines) * TITLE_LINE_H
            y0 = TITLE_ZONE[0] + max(0, (TITLE_ZONE[1] - TITLE_ZONE[0] - block) // 2)
            tglow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            tg = ImageDraw.Draw(tglow)
            for i, ln in enumerate(lines):
                tg.text((TITLE_X, y0 + i * TITLE_LINE_H), ln, fill=accent + (200,), font=self.title_font)
            bg = Image.alpha_composite(bg, _blur_layer(tglow, 7))

            draw = ImageDraw.Draw(bg)
            for i, ln in enumerate(lines):
                draw.text((TITLE_X, y0 + i * TITLE_LINE_H), ln, fill="white", font=self.title_font)

            draw.text((BAR_X0, TIME_Y), "00:00", fill="white", font=self.time_font)
            is_live = getattr(song, "is_live", False)
            end_text = "Live" if is_live else (song.duration or "")
            ew = self.time_font.getlength(end_text)
            draw.text((BAR_X1 - ew, TIME_Y), end_text,
                      fill=light if is_live else "white", font=self.time_font)

            out = bg.convert("RGB")
            if size != (W, H):
                out = out.resize(size, Image.LANCZOS)
            out.save(output)
            try:
                os.remove(temp)
            except OSError:
                pass

            return output
        except Exception:
            return config.DEFAULT_THUMB
