"""The Chirpz face print (0.2.0): the flat artwork that is laid on the 3D box by tools/render_pedal.py.

    python tools/face_paint.py            writes tools/chassis/face.png (the texture)

Our own design, not a copy of any product: a petrol-teal enamel box under a cream and orange screen print.
- the Greasy.wtf mark in a banner at the top;
- three strips of controls, one Q-Link column each: RECORD (cream), HAND (orange), MIXER (cream), a printed scale
  round every knob and the name under it (a standing knob hides what is behind it, never what is under it);
- HOLD, a toggle: KEEP up, LIVE down;
- a record sunk into the lower face: black grooves, the gaps between tracks, "chirpz" in a heavy lowercase on them with
  a small record for the dot of the i, and the orange label with the mark on it;
- SCRATCH and BYPASS footswitch captions with a lamp above each switch.
Everything is drawn from code with fixed seeds. Nothing is traced or copied. MIT, (c) 2026 GreasyCratez.
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import face_geom as G  # noqa: E402
import gc_mark  # noqa: E402

K = 5                                                # texture pixels per face unit
FONT_ARCHIVO = os.path.join(HERE, "fonts", "ArchivoBlack-Regular.ttf")
FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")

TEAL = (34, 98, 104)                                 # the enamel (the 3D box uses the same colour)
CREAM = (242, 234, 216)
CREAM_DIM = (196, 204, 192)
ORANGE = (240, 114, 42)
INK = (14, 16, 18)
LABEL = (236, 108, 34)
LABEL_INK = (38, 16, 8)


def value_noise(w, h, cell, rng, sx=1.0):
    cw = max(1, int(cell * sx))
    small = rng.random((h // cell + 3, w // cw + 3)).astype(np.float32)
    im = Image.fromarray((small * 255).astype(np.uint8), "L").resize((w + 2 * cw, h + 2 * cell), Image.BICUBIC)
    return np.asarray(im.crop((cw, cell, cw + w, cell + h)), np.float32) / 255.0


def font(path, size):
    return ImageFont.truetype(path, int(round(size * K)))


def P(pts):
    return [(x * K, y * K) for x, y in pts]


class Canvas:
    def __init__(self, base):
        self.im = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
        self.d = ImageDraw.Draw(self.im, "RGBA")

    def refresh(self):
        self.d = ImageDraw.Draw(self.im, "RGBA")

    def text(self, xy, s, size, fill=CREAM, path=FONT_ARCHIVO, track=0.0, anchor="mm"):
        """Tracked text centred (or left / right anchored) on xy, in face units."""
        f = font(path, size)
        ws = [self.d.textlength(ch, font=f) for ch in s]
        total = sum(ws) + track * K * (len(s) - 1)
        x = xy[0] * K - (total / 2 if anchor[0] == "m" else (total if anchor[0] == "r" else 0))
        for ch, w_ in zip(s, ws):
            self.d.text((x, xy[1] * K), ch, font=f, fill=tuple(fill) + (255,), anchor="l" + anchor[1])
            x += w_ + track * K
        return total / K

    def line(self, pts, w=1.0, fill=CREAM, alpha=255):
        self.d.line(P(pts), fill=tuple(fill) + (alpha,), width=max(1, int(round(w * K))), joint="curve")

    def disc(self, cx, cy, r, fill, alpha=255):
        self.d.ellipse([(cx - r) * K, (cy - r) * K, (cx + r) * K, (cy + r) * K], fill=tuple(fill) + (alpha,))

    def ring(self, cx, cy, r, w, fill, alpha=255):
        self.d.ellipse([(cx - r) * K, (cy - r) * K, (cx + r) * K, (cy + r) * K], outline=tuple(fill) + (alpha,),
                       width=max(1, int(round(w * K))))

    def rrect(self, box, r, fill=None, outline=None, w=1.0, alpha=255):
        self.d.rounded_rectangle([v * K for v in box], radius=r * K, fill=None if fill is None else tuple(fill) + (alpha,),
                                 outline=None if outline is None else tuple(outline) + (alpha,), width=max(1, int(round(w * K))))

    def paste_mask(self, mask, xy, fill, alpha=255):
        layer = Image.new("RGBA", mask.size, tuple(fill) + (255,))
        layer.putalpha(mask.point(lambda v: v * alpha // 255))
        self.im.alpha_composite(layer, (int(round(xy[0])), int(round(xy[1]))))
        self.refresh()


# ----------------------------------------------------------------------------------------------------------------
# The ground: enamel with a faint orange peel
# ----------------------------------------------------------------------------------------------------------------
def ground():
    w, h = G.FW * K, G.FH * K
    rng = np.random.default_rng(3)
    peel = (value_noise(w, h, 3, rng) - 0.5) * 0.030 + (value_noise(w, h, 40 * K // 5 * 5 // 5, rng) - 0.5) * 0.05
    v = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    lum = 1.0 + peel - 0.05 * v
    return np.array(TEAL, np.float32)[None, None, :] * lum[..., None]


# ----------------------------------------------------------------------------------------------------------------
# The record
# ----------------------------------------------------------------------------------------------------------------
def vinyl_rgb(cx, cy, r, label_r, seed=9):
    """The record's surface as a float RGB array for the whole face: black vinyl, grooves, the smooth gaps between
    tracks, a rolled edge, an orange label. Alpha is 1 inside the disc (soft edge)."""
    w, h = G.FW * K, G.FH * K
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    rr = np.sqrt((xx - cx * K) ** 2 + (yy - cy * K) ** 2) / K
    rn = rr / r
    rng = np.random.default_rng(seed)
    rings = rng.normal(0, 1, 4096).astype(np.float32)
    groove = rings[np.clip((rr * 14).astype(np.int32), 0, 4095)]
    gaps = np.zeros_like(rn)
    for g in (0.54, 0.65, 0.76, 0.88):
        gaps += np.exp(-((rn - g) / 0.007) ** 2)
    b = 17 + 4.5 * groove * (1 - gaps) - 6 * gaps + 9 * np.clip((rn - 0.972) / 0.028, 0, 1)
    rgb = np.stack([b, b, b * 1.05], -1)
    lab = (rr < label_r)[..., None]
    lab_rgb = np.array(LABEL, np.float32)[None, None, :] * (0.97 + 0.03 * groove[..., None] * 0.0)
    rgb = np.where(lab, lab_rgb, rgb)
    edge = (np.abs(rr - label_r) < 0.7)[..., None]
    rgb = np.where(edge, rgb * 0.55, rgb)
    a = np.clip((r - rr) * K * 0.8, 0, 1)
    m = Image.new("L", (w, h), 0)                       # stop short of the rolled edge: the enamel shows round the record
    ImageDraw.Draw(m).rounded_rectangle([15 * K, 15 * K, (G.FW - 15) * K, (G.FH - 15) * K], radius=14 * K, fill=255)
    a = a * (np.asarray(m.filter(ImageFilter.GaussianBlur(0.6 * K)), np.float32) / 255.0)
    return rgb, a


def small_record(r):
    """The i's dot: a record with a label, r face units, as an RGBA image."""
    size = int(r * 2 * K + 8)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    c = size / 2
    rr = np.sqrt((xx - c) ** 2 + (yy - c) ** 2)
    rn = rr / (r * K)
    b = 19 + 6 * np.sin(rr * 0.9) * (rn < 1)
    rgb = np.stack([b, b, b * 1.05], -1)
    lab = (rn < 0.40)[..., None]
    rgb = np.where(lab, np.array(LABEL, np.float32)[None, None, :], rgb)
    rgb = np.where((rn < 0.07)[..., None], np.array((8, 8, 10), np.float32), rgb)
    a = np.clip((r * K - rr) * 1.0, 0, 1)
    im = Image.fromarray(np.concatenate([np.clip(rgb, 0, 255), (a * 255)[..., None]], -1).astype(np.uint8), "RGBA")
    d = ImageDraw.Draw(im)
    d.ellipse([c - r * K, c - r * K, c + r * K, c + r * K], outline=(8, 8, 10, 255), width=max(1, int(0.5 * K)))
    return im


def wordmark_image(xh):
    """'chirpz' (a dotless i) in a heavy lowercase, warm white with a dark keyline. xh = x-height in texture pixels.
    Returns (RGBA image, x of the i's centre, y of the x-height's top, baseline y), all in that image."""
    word = "chırpz"
    K3 = 3
    f = ImageFont.truetype(FONT_ARCHIVO, 600)
    glyphs = []
    for ch in word:
        m = Image.new("L", (900, 1000), 0)
        ImageDraw.Draw(m).text((100, 700), ch, font=f, fill=255, anchor="ls")
        bb_ = m.getbbox()
        glyphs.append((m.crop(bb_), 700 - bb_[3]))
    sv = xh * K3 / glyphs[0][0].height
    pad = 10 * K3
    items, x = [], float(pad)
    top = desc = 0
    for ch, (g, below) in zip(word, glyphs):
        gw, gh = max(1, int(round(g.width * sv * 0.86))), max(1, int(round(g.height * sv)))
        gi = g.resize((gw, gh), Image.LANCZOS)
        b = int(round(below * sv))
        items.append((ch, gi, x, b))
        top = max(top, gh + b)
        desc = max(desc, -b)
        x += gw + xh * K3 * 0.03
    cw = int(x + pad)
    base_y = pad + top
    ch_ = base_y + desc + pad
    letters = Image.new("L", (cw, ch_), 0)
    i_cx = 0
    for ch, gi, gx, below in items:
        y = base_y - below - gi.height
        letters.paste(ImageChops.lighter(letters.crop((int(gx), y, int(gx) + gi.width, y + gi.height)), gi), (int(gx), y))
        if ch == "ı":
            i_cx = gx + gi.width / 2
    xtop = base_y - xh * K3
    yy = np.mgrid[0:ch_, 0:cw][0].astype(np.float32)
    t = np.clip((yy - xtop) / max(1, base_y - xtop), 0, 1)
    hi, lo = np.array((252, 250, 244), np.float32), np.array((214, 206, 192), np.float32)
    rgb = hi[None, None, :] * (1 - t[..., None]) + lo[None, None, :] * t[..., None]
    a = np.asarray(letters, np.float32)
    edge = np.asarray(letters.filter(ImageFilter.MaxFilter(2 * K3 + 1)), np.float32)
    w_ = (a / 255.0)[..., None]
    rgb = rgb * w_ + np.array((8, 8, 10), np.float32)[None, None, :] * (1 - w_)
    big = Image.fromarray(np.concatenate([np.clip(rgb, 0, 255), np.maximum(a, edge)[..., None]], -1).astype(np.uint8), "RGBA")
    img = big.resize((cw // K3, ch_ // K3), Image.LANCZOS)
    return img, i_cx / K3, xtop / K3, base_y / K3


# ----------------------------------------------------------------------------------------------------------------
# Parts of the print
# ----------------------------------------------------------------------------------------------------------------
def banner(c):
    mw = 108
    m = gc_mark.mask(int(mw * K))
    c.paste_mask(m, ((G.FW / 2 - mw / 2) * K, (30 - m.height / K / 2) * K), CREAM)
    for side in (-1, 1):
        x0 = G.FW / 2 + side * 66
        x1 = G.FW / 2 + side * 132
        c.line([(x0, 30), (x1, 30)], w=0.7, fill=CREAM, alpha=200)
        c.disc(x1, 30, 1.8, CREAM, 220)
        c.line([(x0, 26), (x0 + side * 10, 26)], w=0.5, fill=CREAM, alpha=130)
        c.line([(x0, 34), (x0 + side * 10, 34)], w=0.5, fill=CREAM, alpha=130)


def pinstripe(c):
    c.rrect([19, 19, G.FW - 19, G.FH - 19], 15, outline=ORANGE, w=0.9, alpha=235)


TITLES = (("RECORD", CREAM), ("HAND", ORANGE), ("MIXER", CREAM))
# knob -> (name shown, tick count or None for a plain 11-tick scale, end words)
SCALES = {"Grab": ("GRAB", 4), "Cue": ("CUE", None), "Pattern": ("PATTERN", 16), "Reach": ("REACH", None),
          "Rate": ("RATE", 3), "Fill": ("FILL", 10), "Beat": ("BEAT", None), "Deck": ("DECK", None)}


def strips(c):
    for (title, ink), cx in zip(TITLES, G.COLS):
        c.text((cx, 62), title, 12.5, ink, track=3.0)
        c.line([(cx - 34, 74), (cx + 34, 74)], w=0.6, fill=ink, alpha=150)
    for dx in ((G.COLS[0] + G.COLS[1]) / 2, (G.COLS[1] + G.COLS[2]) / 2):
        for yy in range(62, 362, 8):
            c.disc(dx, yy, 0.8, ORANGE, 150)


def knob_scales(c):
    for name, (u, v) in G.KNOBS.items():
        label, n = SCALES[name]
        ink = ORANGE if name in G.HAND else CREAM
        r0 = G.KNOB_R + 6.0
        count = n if n else 11
        for i in range(count):
            a = math.radians(-150 + 300 * i / (count - 1))
            end = i in (0, count - 1)
            if n:
                c.disc(u + r0 * math.sin(a), v - r0 * math.cos(a), 1.45 if end else 1.15, ink, 235)
            else:
                rr = r0 + (4.4 if end else 2.6 if i == count // 2 else 1.6)
                c.line([(u + r0 * math.sin(a), v - r0 * math.cos(a)), (u + rr * math.sin(a), v - rr * math.cos(a))], w=1.05 if end else 0.8, fill=ink, alpha=235)
        c.text((u, v + 42), label, 12.5 if name != "Pattern" else 12.5, ink, path=FONT_ARCHIVO, track=1.2)


def hold_labels(c):
    tx, ty = G.TOGGLE
    c.text((tx, ty - 29), "KEEP", 10.5, CREAM, track=1.0)
    c.text((tx, ty + 24), "LIVE", 10.5, CREAM, track=1.0)
    c.ring(tx, ty, 15.5, 0.8, CREAM, 190)
    c.text((tx, ty + 42), "HOLD", 12.5, CREAM, track=1.2)


def record(c):
    cx, cy = G.REC_C
    rgb, a = vinyl_rgb(cx, cy, G.REC_R, G.LABEL_R)
    base = np.asarray(c.im.convert("RGB"), np.float32)
    out = base * (1 - a[..., None]) + rgb * a[..., None]
    c.im = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    c.refresh()
    # a hairline round the record's rim
    c.ring(cx, cy, G.REC_R - 0.4, 0.8, (6, 6, 8), 220)
    # the label: a printed ring, the mark
    c.ring(cx, cy, G.LABEL_R - 6, 0.55, LABEL_INK, 180)
    mw = 82
    m = gc_mark.mask(int(mw * K))
    c.paste_mask(m, ((cx - mw / 2) * K, (cy - 33 - m.height / K / 2) * K), LABEL_INK, 245)
    c.text((cx, cy - 56), "SIDE A", 7.5, LABEL_INK, path=FONT_SEMI, track=1.6)


def wordmark(c):
    wm, icx, xtop, base = wordmark_image(int(G.WORD_XH * K))
    wx = int(G.FW * K / 2 - wm.width / 2)
    wy = int(G.WORD_BASE * K - base)
    sh = Image.new("RGBA", c.im.size, (0, 0, 0, 0))
    sh.alpha_composite(wm, (wx + 2 * K // 2, wy + 3 * K // 2))
    shadow = Image.new("RGBA", c.im.size, (0, 0, 0, 0))
    shadow.putalpha(sh.getchannel("A").point(lambda v: int(v * 0.55)))
    c.im.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(K * 0.9)))
    c.im.alpha_composite(wm, (wx, wy))
    dot = small_record(G.WORD_XH * 0.20)
    c.im.alpha_composite(dot, (int(wx + icx - dot.width / 2), int(wy + xtop - 0.34 * G.WORD_XH * K - dot.height / 2)))
    c.refresh()


def footswitch_marks(c):
    for name, word in (("Scratch", "SCRATCH"), ("Engage", "BYPASS")):
        u, v = G.FS[name]
        c.text((u, 480), word, 12, CREAM, track=1.6)
        lu, lv = G.LEDS[name]
        c.disc(lu, lv, G.LED_R + 2.6, (6, 8, 10), 255)
        c.ring(lu, lv, G.LED_R + 2.6, 0.7, CREAM, 220)
        # the footswitch's ring on the print
        c.ring(u, v, 46, 0.9, CREAM, 150)


def side_labels(c):
    c.text((G.FW - 6, G.JACK_V), "", 1)


def paint():
    c = Canvas(ground())
    record(c)
    wordmark(c)
    strips(c)
    knob_scales(c)
    hold_labels(c)
    footswitch_marks(c)
    pinstripe(c)
    c.rrect([112, 15, G.FW - 112, 24], 0, fill=TEAL)       # the stripe stops for the mark
    banner(c)
    return c.im.convert("RGB")


if __name__ == "__main__":
    out_dir = os.path.join(HERE, "chassis")
    os.makedirs(out_dir, exist_ok=True)
    im = paint()
    im.save(os.path.join(out_dir, "face.png"), optimize=True)
    print("face_paint: %dx%d -> %s" % (im.width, im.height, os.path.join(out_dir, "face.png")))
