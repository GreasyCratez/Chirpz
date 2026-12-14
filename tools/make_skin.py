#!/usr/bin/env python3
"""Chirpz skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

The first screen is split between the pedal (left, upright, about 470 x 612 px) and its MORE panel (right).

The face is ours, not a copy of any product: a satin graphite box with an orange pinstripe and warm white print, and
a record half sunk into the lower part of the face, its grooves catching the light, its orange label carrying our
crate mark. Three strips of knobs, one per Q-Link column: RECORD (GRAB, CUE and the HOLD lever) in silver, HAND
(PATTERN, whose value glows amber like an LED display, REACH, RATE) in orange, MIXER (FILL, BEAT, DECK) in silver.
The wordmark "chirpz" sits on the grooves; the dot of its i is a small record. Two LEDs in chrome bezels (SCRATCH
amber, BYPASS red) over two round chrome footswitches.

Tabs (function keys; PEDAL has two sub-tabs that show the same screen with different Q-Link banks):
  PEDAL   the face. Q-Link banks in columns: A Grab / Cue / Hold, B Pattern / Reach / Rate, C Fill / Beat / Deck,
          D the footswitch strip Scratch / Engage.
  MORE    (second press of PEDAL) E Snap / Pitch / Speed / Feel, F Curve / Hamster / Tone / End,
          G Quantize / Swing / Width / Level.
  BENT    the circuit-bent DSP board (tools/bent_board.py, shared by the family; tools/bent_spec.py).

One layout table drives both the TUI.json and the preview renders, so the previews show exactly the geometry the MPC
gets (text is approximate: the MPC draws value labels in Titillium Web).

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>] [--marker-font <path, mock-ups only>]
"""
import argparse
import json
import math
import os
import shutil
import sys
import tempfile

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, menu_overlay_data, overlay_component)
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402  (registers Chirpz's teal mask and turntable mascot)

FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
FONT_MONT = os.path.join(HERE, "fonts", "Montserrat-VF.ttf")
FONT_ARCHIVO = os.path.join(HERE, "fonts", "ArchivoBlack-Regular.ttf")


def _font_shim():
    """bent_board.py draws its board text in Windows' Bahnschrift and Consolas (the family is built on Windows). Away
    from Windows those files are missing, so point the board at stand-ins from tools/fonts and the system: the BENT page
    then renders anywhere, and on Windows nothing changes."""
    if os.path.isfile(os.path.join(bent_board.SYS_FONTS, "bahnschrift.ttf")):
        return
    mono = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
    monob = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
    sub = {"bahnschrift.ttf": FONT_SEMI, "consola.ttf": mono if os.path.isfile(mono) else FONT_MED,
           "consolab.ttf": monob if os.path.isfile(monob) else FONT_SEMI}
    d = tempfile.mkdtemp(prefix="chirpz_fonts_")
    for name, src in sub.items():
        shutil.copyfile(src, os.path.join(d, name))
    bent_board.SYS_FONTS = d


_font_shim()

# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/chirp_params.h (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Level", "Grab", "Cue", "Hold", "Pattern", "Reach", "Rate", "Fill", "Beat", "Deck", "Scratch", "Engage",
          "Snap", "Pitch", "Speed", "Feel", "Curve", "Hamster", "Tone", "End", "Quantize", "Swing", "Width",
          "Wow", "Skip", "Drag", "Grit", "Static", "Bounce", "Flip", "Bend"]
P = {n: i for i, n in enumerate(PARAMS)}
# Parameters with a list of choices (filled from build/params.json in main()). host_sim guesses "choice" for any knob
# whose text takes few values (Swing reads "50 %" .. "75 %"), so only these are taken as menus.
MENU_PARAMS = ["Grab", "Pattern", "Rate", "Fill", "Speed", "Curve", "End", "Quantize", "Flip"]
CHOICES = {}
BOOLS = ["Hold", "Scratch", "Engage", "Snap", "Hamster", "Bend"]


def H(name):
    return "Parameter %d" % P[name]


# ------------------------------------------------------------------------------------------------------------------
# Palette: satin graphite, warm white print, label orange, chrome and silver
# ------------------------------------------------------------------------------------------------------------------
BODY_HI = (60, 60, 66)          # satin graphite, lit (top left)
BODY_LO = (19, 19, 22)          # in shade (bottom right)
CREAM = (243, 239, 229)         # the print
CREAM_DIM = (170, 166, 158)
CREAM_SOFT = (212, 206, 194)
DARK = (18, 14, 12)
ORANGE_INK = (255, 150, 70)     # the labels of the HAND strip, the pinstripe
ORANGE_DEEP = (196, 80, 22)
AMBER = (255, 184, 64)          # the PATTERN readout
SILVER_BASE, SILVER_LIT = (126, 128, 134), (238, 240, 246)
ORANGE_BASE, ORANGE_LIT = (204, 82, 20), (255, 172, 98)
LABEL = (236, 108, 34)          # the record's label
LABEL_INK = (40, 16, 6)
HID_TOP, HID_BOT = (36, 34, 36), (14, 13, 14)       # the MORE panel: a black felt slipmat
BG_TOP, BG_BOT = (26, 24, 24), (10, 9, 9)
RED_LED = (255, 64, 56)
AMBER_LED = (255, 176, 48)
W, HT = 1280, 628
SS = 4

# Face geometry: the left of the screen.
FACE_X, FACE_Y, FACE_W, FACE_H = 16, 8, 470, 612
COLS = [96, 251, 406]
KNOB, KNOB3 = 66, 52
K1Y, K2Y, K3Y = 56, 184, 310
PDY1, PDY2, PDY3 = 33, 31, 27  # knob bottom -> top of the value slot
NAME_DY1, NAME_DY2, NAME_DY3 = 46, 45, 39   # knob centre -> printed name centre
PILL_W, VAL_H = 92, 18
WIDE_PILL = 132                # the value slot of PATTERN and FILL: their choices are long ("2 Beats / 4 Bars")
CELL_W = 110
WIDE_CELL = 140
QHALF = 72                     # half the width of a Q-Link column frame
COL_TOP = 12
COL_BOT = K3Y + KNOB3 // 2 + PDY3 + VAL_H + 6
WORD_BASE = 470                # wordmark baseline
WORD_XH = 50                   # wordmark x-height
REC_C, REC_R = (251, 642), 250  # the record sunk into the face: centre (below the face's bottom edge), radius
LABEL_R = 76
LED_Y, LEDS = 498, 40
FS_LABEL_Y = 527
FS_Y, FS = 579, 74
JACK_L = (282, 400)
JACK_R = (182, 282, 400)
# MORE: the right part of the screen. Three columns of four items.
HID_X, HID_W = 506, 766
HCOLS = [634, 889, 1144]
HHALF = 92
HKNOB = 58
HID_TY = [58, 170, 282, 394]   # item tops (caption centre)
HID_PDY = 18
HCELL_W = 170                  # a MORE knob's cell: wide enough to hold its range words
HID_GAP = 18                   # Q-Link frame gap round each column's controls
HPILL_W, HPILL_H = 150, 44


def font(path, size):
    return ImageFont.truetype(path, size)


def mont(size, weight="Medium"):
    f = ImageFont.truetype(FONT_MONT, size)
    f.set_variation_by_name(weight)
    return f


def rgba(rgb, a=255):
    return tuple(rgb) + (a,)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    """Text with letter spacing. anchor 'mm' = centred on xy."""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    asc, desc = fnt.getmetrics()
    y = xy[1] - (asc + desc) / 2 + desc * 0.35 if anchor[1] == "m" else xy[1]
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + track
    return total


def text_width(text, fnt, track):
    tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    return sum(tmp.textlength(ch, font=fnt) for ch in text) + track * (len(text) - 1)


def rotated_text(text, fnt, fill, track=1.5, pad=4, ccw=True):
    """Text rotated 90 degrees (ccw: reads bottom to top), as an RGBA image."""
    tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    widths = [tmp.textlength(ch, font=fnt) for ch in text]
    total = int(sum(widths) + track * (len(text) - 1)) + 2 * pad
    asc, desc = fnt.getmetrics()
    im = Image.new("RGBA", (total, asc + desc + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    tracked(d, (pad, pad), text, fnt, fill, track, anchor="lt")
    return im.rotate(90 if ccw else -90, expand=True, resample=Image.BICUBIC)


def downsample(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def linear(w, h, c1, c2, angle_deg=90):
    """Linear gradient; angle 90 = top to bottom, 0 = left to right."""
    a = math.radians(angle_deg)
    dx, dy = math.cos(a), math.sin(a)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    p = xx * dx + yy * dy
    t = (p - p.min()) / max(1e-6, p.max() - p.min())
    c1, c2 = np.array(c1, np.float32), np.array(c2, np.float32)
    arr = c1[None, None, :] + (c2 - c1)[None, None, :] * t[..., None]
    return Image.fromarray(np.clip(arr + 0.5, 0, 255).astype(np.uint8), "RGB")


def circle_mask(size, r, cx=None, cy=None):
    m = Image.new("L", (size, size), 0)
    cx = size / 2 if cx is None else cx
    cy = size / 2 if cy is None else cy
    ImageDraw.Draw(m).ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    return m


def glaze(im, shape, box_or_pts, fill, width=0):
    """Composite a translucent ellipse / line / polygon over an RGBA image; returns the new image."""
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    if shape == "ellipse":
        od.ellipse(box_or_pts, fill=fill)
    elif shape == "line":
        od.line(box_or_pts, fill=fill, width=width)
    else:
        od.polygon(box_or_pts, fill=fill)
    return Image.alpha_composite(im, ov)


def hex_points(cx, cy, r, rot=0.0):
    return [(cx + r * math.cos(math.radians(60 * k + rot)), cy + r * math.sin(math.radians(60 * k + rot))) for k in range(6)]


def metal(big, cx, cy, r, base=168, amp=70, lobes=2, rot=-35.0, spin=True, seed=1, tint=(1.0, 1.0, 1.02)):
    """Polished or spun metal disc (RGBA, big x big): brightness swings round the angle (the room reflected in it),
    a lit top-left, fine concentric spin lines."""
    yy, xx = np.mgrid[0:big, 0:big].astype(np.float32)
    dx, dy = xx - cx, yy - cy
    rr = np.sqrt(dx * dx + dy * dy)
    ang = np.arctan2(dy, dx)
    b = base + amp * np.cos(lobes * (ang - math.radians(rot)))
    b += 22 * np.cos(ang - math.radians(-135))                         # top-left light
    if spin:
        rng = np.random.default_rng(seed)
        rings = rng.normal(0, 1, 4096).astype(np.float32)
        idx = np.clip((rr / max(r, 1) * 4000).astype(np.int32), 0, 4095)
        b += 7 * rings[idx]
    b = np.clip(b, 0, 255)
    rgb = np.stack([b * tint[0], b * tint[1], b * tint[2]], -1)
    a = np.clip((r - rr) * 1.5, 0, 1) * 255
    arr = np.concatenate([np.clip(rgb, 0, 255), a[..., None]], -1).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")





# ------------------------------------------------------------------------------------------------------------------
# Hardware
# ------------------------------------------------------------------------------------------------------------------
def knob_strip(size, base, lit, frames=127, sweep=300.0, pointer=(252, 252, 250)):
    """The pedal's anodised-aluminium knob from above, lit from the top left: a knurled skirt (a fine diamond knurl with
    bright ticks on the lit side), a bevel, a smooth spun top with a concentric sheen and a white line pointer from the
    centre across the rim (the pointer's colour is a parameter: dark on the silver knobs). Height map style: every pixel gets a shade from the light, then a colour from the shade."""
    big = size * SS
    c = big / 2
    R = big * 0.455
    yy, xx = np.mgrid[0:big, 0:big].astype(np.float32)
    dx, dy = xx - c, yy - c
    rr = np.sqrt(dx * dx + dy * dy)
    ang = np.arctan2(dy, dx)
    rn = rr / R
    L = np.cos(ang - math.radians(-135))                       # +1 towards the light (top left)
    # skirt
    n_k = 54
    pat = 0.5 * (np.cos(n_k * ang + 24 * rn) + np.cos(n_k * ang - 24 * rn))
    lit_w = np.clip(L * 0.5 + 0.55, 0, 1.2)
    s_sk = 0.78 + 0.26 * L + 0.17 * pat * (0.55 + 0.45 * lit_w)
    s_sk += 0.34 * np.clip(pat - 0.50, 0, 1) * lit_w                       # bright ticks catch the light
    s_sk -= 0.30 * np.clip((rn - 0.93) / 0.07, 0, 1) * (1.15 - 0.6 * lit_w)    # rolled-off outer edge
    # top face
    t = np.clip(rn / 0.80, 0, 1)
    rng = np.random.default_rng(7)
    rings = rng.normal(0, 1, 2048).astype(np.float32)
    ridx = np.clip((rn * 2000).astype(np.int32), 0, 2047)
    s_top = 1.0 + 0.20 * L * t + 0.11 * np.cos(2 * (ang + math.radians(38))) * t ** 2 + 0.018 * rings[ridx]
    s_top += 0.018 * np.cos(rn * 60)
    bevel = np.clip((rn - 0.725) / 0.075, 0, 1)                           # the chamfer between top and skirt
    s_top += bevel * (0.46 * L - 0.04)
    shade = np.where(rn > 0.80, s_sk, s_top)
    shade = np.where(np.abs(rn - 0.80) < 0.012, 0.50, shade)               # the gap line between top and skirt
    base_a = np.array(base, np.float32)
    lit_a = np.array(lit, np.float32)
    dark_a = base_a * 0.18
    sh = shade[..., None]
    col = np.where(sh < 1.0, dark_a + (base_a - dark_a) * np.clip((sh - 0.2) / 0.8, 0, 1),
                   base_a + (lit_a - base_a) * np.clip((sh - 1.0) / 0.45, 0, 1))
    col += np.clip(sh - 1.45, 0, 1) * 160                                  # specular
    a = np.clip((R - rr) * 1.4, 0, 1) * 255
    body = Image.fromarray(np.concatenate([np.clip(col, 0, 255), a[..., None]], -1).astype(np.uint8), "RGBA")
    shadow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse([c - R + big * 0.025, c - R + big * 0.06, c + R + big * 0.045, c + R + big * 0.085],
                                   fill=(30, 24, 16, 120))
    shadow = shadow.filter(ImageFilter.GaussianBlur(big * 0.03))
    ground = Image.alpha_composite(shadow, body)
    d0 = ImageDraw.Draw(ground)
    d0.ellipse([c - R, c - R, c + R, c + R], outline=tuple(int(v * 0.35) for v in base) + (200,), width=max(1, int(SS * 0.8)))
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi in range(frames):
        v = fi / (frames - 1)
        an = math.radians(-90 - sweep / 2 + sweep * v)
        im = ground.copy()
        ux, uy = math.cos(an), math.sin(an)
        px, py = -uy, ux
        half = big * 0.036

        def quad(r0, r1, hw, ox=0.0, oy=0.0):
            return [(c + ux * r0 + px * hw + ox, c + uy * r0 + py * hw + oy), (c + ux * r1 + px * hw + ox, c + uy * r1 + py * hw + oy),
                    (c + ux * r1 - px * hw + ox, c + uy * r1 - py * hw + oy), (c + ux * r0 - px * hw + ox, c + uy * r0 - py * hw + oy)]
        dd = ImageDraw.Draw(im)
        dd.polygon(quad(R * 0.02, R * 0.90, half + SS * 0.9, SS * 0.7, SS * 0.9), fill=tuple(int(v * 0.30) for v in base) + (150,))   # slot shade
        dd.polygon(quad(R * 0.02, R * 0.90, half), fill=tuple(pointer) + (255,))                                                    # the white pointer
        dd.line([(c + ux * R * 0.04 + px * half * 0.55, c + uy * R * 0.04 + py * half * 0.55),
                 (c + ux * R * 0.88 + px * half * 0.55, c + uy * R * 0.88 + py * half * 0.55)], fill=tuple(min(255, v + 30) for v in pointer) + (255,), width=max(1, SS // 2))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def chrome_ring(big, c, r_out, r_in, base=170, amp=60, rot=-40):
    """A flat chrome ring (washer): the metal disc with its middle left for the next part."""
    im = metal(big, c, c, r_out, base=base, amp=amp, lobes=2, rot=rot, spin=False)
    m = Image.new("L", (big, big), 255)
    ImageDraw.Draw(m).ellipse([c - r_in, c - r_in, c + r_in, c + r_in], fill=0)
    im.putalpha(ImageChops.multiply(im.getchannel("A"), m))
    return im


def stomp(size, pressed=False):
    """A round chrome footswitch from above, as on the pedal: a washer, a knurled collar, a dark gap, a polished bezel and a
    brushed, slightly domed cap. (The real pedal's collar is a hex nut; the brief asks for round.)"""
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([c - big * 0.47 + SS * 2, c - big * 0.47 + SS * 5, c + big * 0.47 + SS * 2, c + big * 0.47 + SS * 5],
                               fill=(40, 32, 20, 130))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(big * 0.03)))
    im = Image.alpha_composite(im, metal(big, c, c, big * 0.485, base=160, amp=54, lobes=2, rot=-40, spin=False))   # washer
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.485, c - big * 0.485, c + big * 0.485, c + big * 0.485], outline=(96, 94, 92, 255), width=SS)
    im = Image.alpha_composite(im, metal(big, c, c, big * 0.43, base=196, amp=60, lobes=3, rot=-30, spin=False))     # collar
    d = ImageDraw.Draw(im)
    for k in range(72):                                                                                              # its knurl
        a = 2 * math.pi * k / 72
        lit = math.cos(a + math.radians(135))
        col = (255, 255, 255, int(40 + 90 * max(0.0, lit))) if k % 2 == 0 else (60, 60, 64, int(60 + 60 * max(0.0, -lit)))
        d.line([(c + math.cos(a) * big * 0.395, c + math.sin(a) * big * 0.395), (c + math.cos(a) * big * 0.428, c + math.sin(a) * big * 0.428)],
               fill=col, width=max(1, int(SS * 0.7)))
    d.ellipse([c - big * 0.43, c - big * 0.43, c + big * 0.43, c + big * 0.43], outline=(90, 90, 94, 255), width=SS)
    d.ellipse([c - big * 0.375, c - big * 0.375, c + big * 0.375, c + big * 0.375], fill=(44, 44, 48, 255))          # the gap
    im = Image.alpha_composite(im, metal(big, c, c, big * 0.355, base=158, amp=74, lobes=2, rot=140, spin=False))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.355, c - big * 0.355, c + big * 0.355, c + big * 0.355], outline=(84, 84, 90, 255), width=SS)
    dy = SS * 2 if pressed else 0
    capr = big * (0.285 if not pressed else 0.27)
    d.ellipse([c - capr - SS * 2, c - capr - SS * 2 + dy, c + capr + SS * 2, c + capr + SS * 2 + dy], fill=(80, 80, 86, 255))
    im = Image.alpha_composite(im, metal(big, c, c + dy, capr, base=216, amp=30, lobes=2, rot=-40, spin=True, seed=3))
    sheen = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sheen).ellipse([c - capr * 0.62, c - capr * 0.70 + dy, c + capr * 0.05, c - capr * 0.10 + dy], fill=(255, 255, 255, 70))
    im = Image.alpha_composite(im, sheen.filter(ImageFilter.GaussianBlur(capr * 0.12)))
    return downsample(im, size, size)


def lever_strip(w, h, positions, disc, deco=None):
    """A toggle cell: the lever disc at the top, the legend below it (printed into the cell, so a Q-Link frame never
    cuts it). deco(draw, bw, bh) draws the legend at SS x scale."""
    bw, bh = w * SS, h * SS
    base = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    if deco:
        deco(ImageDraw.Draw(base), bw, bh)
    strip = Image.new("RGBA", (w, h * len(positions)), (0, 0, 0, 0))
    for fi, pos in enumerate(positions):
        im = base.copy()
        tg = toggle_disc(disc * SS, disc * SS / 2, pos)
        im.alpha_composite(tg, (int(bw / 2 - disc * SS / 2), 0))
        strip.paste(downsample(im, w, h), (0, fi * h))
    return strip


def small_lever_strip(size, positions):
    big = size * SS
    strip = Image.new("RGBA", (size, size * len(positions)), (0, 0, 0, 0))
    for fi, pos in enumerate(positions):
        strip.paste(downsample(toggle_disc(big, big / 2, pos), size, size), (0, fi * size))
    return strip



def toggle_disc(big, c, pos, cy=None):
    """Mini toggle from above: knurled ring nut, hex nut, bushing, chrome bat (pos -1 / 0 / 1)."""
    cy = c if cy is None else cy
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([c - big * 0.44 + SS * 2, cy - big * 0.44 + SS * 4, c + big * 0.44 + SS * 2, cy + big * 0.44 + SS * 4],
                               fill=(30, 24, 16, 110))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(SS * 3)))
    ring_r = big * 0.44
    im = Image.alpha_composite(im, metal(big, c, cy, ring_r, base=150, amp=45, lobes=1, rot=-135, spin=False))
    d = ImageDraw.Draw(im)
    for k in range(64):                                   # the knurl
        a = 2 * math.pi * k / 64
        lit = math.cos(a + math.radians(135))
        col = (255, 255, 255, int(50 + 70 * max(0.0, lit))) if k % 2 == 0 else (30, 30, 34, int(80 + 60 * max(0.0, -lit)))
        d.line([(c + math.cos(a) * ring_r * 0.78, cy + math.sin(a) * ring_r * 0.78),
                (c + math.cos(a) * ring_r * 0.99, cy + math.sin(a) * ring_r * 0.99)], fill=col, width=max(1, int(SS * 0.9)))
    d.ellipse([c - ring_r, cy - ring_r, c + ring_r, cy + ring_r], outline=(40, 40, 44, 220), width=SS)
    hx = hex_points(c, cy, big * 0.34, 0)
    m = Image.new("L", (big, big), 0)
    ImageDraw.Draw(m).polygon(hx, fill=255)
    nut = metal(big, c, cy, big * 0.34, base=180, amp=55, lobes=1, rot=-135, spin=False)
    nut.putalpha(ImageChops.multiply(nut.getchannel("A"), m))
    im = Image.alpha_composite(im, nut)
    d = ImageDraw.Draw(im)
    d.polygon(hx, outline=(70, 70, 76, 255))
    im = Image.alpha_composite(im, metal(big, c, cy, big * 0.20, base=170, amp=60, lobes=1, rot=-135, spin=False))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.12, cy - big * 0.12, c + big * 0.12, cy + big * 0.12], fill=(34, 32, 36, 255))
    tip = (c + pos * big * 0.27, cy)
    if pos:
        for k in range(16, 0, -1):
            t = k / 16
            w_ = big * (0.06 + 0.035 * (1 - t))
            px_ = c + (tip[0] - c) * t
            col = mix((252, 252, 252), (120, 120, 128), 0.2 + 0.55 * (1 - t))
            d.ellipse([px_ - w_, cy - w_, px_ + w_, cy + w_], fill=rgba(col))
    ball = metal(big, tip[0], tip[1], big * (0.095 if pos else 0.125), base=200, amp=50, lobes=1, rot=-135, spin=False)
    im = Image.alpha_composite(im, ball)
    return glaze(im, "ellipse", [tip[0] - big * 0.05, tip[1] - big * 0.065, tip[0] + big * 0.0, tip[1] - big * 0.02], (255, 255, 255, 210))



def led_strip(size, colours):
    """LED: chrome bezel and a lens per frame (None = dark)."""
    big = size * SS
    c = big / 2
    strip = Image.new("RGBA", (size, size * len(colours)), (0, 0, 0, 0))
    for fi, col in enumerate(colours):
        im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        if col:
            glow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
            ImageDraw.Draw(glow).ellipse([c - big * 0.48, c - big * 0.48, c + big * 0.48, c + big * 0.48], fill=rgba(col, 150))
            im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(big * 0.10)))
        sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(sh).ellipse([c - big * 0.34, c - big * 0.30, c + big * 0.38, c + big * 0.40], fill=(0, 0, 0, 140))
        im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(SS * 2)))
        im = Image.alpha_composite(im, metal(big, c, c, big * 0.34, base=178, amp=62, lobes=2, rot=-40, spin=False))
        d = ImageDraw.Draw(im)
        d.ellipse([c - big * 0.22, c - big * 0.22, c + big * 0.22, c + big * 0.22], fill=(30, 30, 34, 255))
        lens = col if col else (112, 116, 112)
        d.ellipse([c - big * 0.17, c - big * 0.17, c + big * 0.17, c + big * 0.17], fill=rgba(lens))
        if col:
            d.ellipse([c - big * 0.09, c - big * 0.09, c + big * 0.09, c + big * 0.09], fill=rgba(mix(col, (255, 255, 255), 0.6)))
        im = glaze(im, "ellipse", [c - big * 0.10, c - big * 0.13, c - big * 0.01, c - big * 0.06], (255, 255, 255, 150))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def pill_button(text, on, w, h, colour, text_on=DARK, sub=None, led=None):
    """A touch button. led = the lamp colour of a latching button: a small LED in a chrome bezel at the left end of the
    pill, lit while the button is engaged and dark while it is off, so its state reads at a glance like the footswitch
    LEDs on the face."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([SS, SS, w * SS - SS, h * SS - SS], radius=min(h, 22) * SS / 2,
                        fill=rgba(colour) if on else (0, 0, 0, 80), outline=rgba(colour), width=int(SS * 1.6))
    tc = rgba(text_on) if on else rgba(colour)
    tx = w * SS / 2
    if led:
        ls = int(h * 0.62)                                        # the LED's frame, like the face LEDs but smaller
        lamp = frame(led_strip(ls, [None, led]), 1 if on else 0, 2).resize((ls * SS, ls * SS), Image.LANCZOS)
        fade = Image.new("L", lamp.size, 0)                       # round off the glow: the strip's square frame clips it
        ImageDraw.Draw(fade).ellipse([ls * SS * 0.06] * 2 + [ls * SS * 0.94] * 2, fill=255)
        fade = fade.filter(ImageFilter.GaussianBlur(ls * SS * 0.06))
        lamp.putalpha(Image.fromarray((np.asarray(lamp.getchannel("A"), np.float32) * np.asarray(fade, np.float32) / 255).astype(np.uint8)))
        lx, ly = int(h * SS * 0.50 - ls * SS / 2 + SS * 2), int((h * SS - ls * SS) / 2)
        big.alpha_composite(lamp, (lx, ly))
        tx = (lx + ls * SS + w * SS - SS * 6) / 2                 # the text centred in the room right of the LED
    if sub:
        tracked(d, (tx, h * SS * 0.40), text, mont(int(h * SS * 0.42), "Bold"), tc, track=SS)
        tracked(d, (tx, h * SS * 0.76), sub, font(FONT_SEMI, 15 * SS), tc, track=SS * 1.2)
    else:
        tracked(d, (tx, h * SS / 2), text, font(FONT_SEMI, int(min(h * 0.46, 19) * SS)), tc, track=SS * 1.2)
    return downsample(big, w, h)


def round_button(size, label, on, colour=CREAM, fpx=17):
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    if on:
        glow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse([big * 0.02, big * 0.02, big * 0.98, big * 0.98], fill=rgba(colour, 130))
        im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(big * 0.06)))
    d = ImageDraw.Draw(im)
    d.ellipse([big * 0.08, big * 0.08, big * 0.92, big * 0.92], fill=rgba(colour) if on else (26, 25, 24, 255),
              outline=rgba(colour), width=int(SS * 2.2))
    tracked(d, (c, c), label, font(FONT_SEMI, int(fpx * SS)), rgba(DARK) if on else rgba(colour), track=SS * 0.6)
    return downsample(im, size, size)




def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))



# ------------------------------------------------------------------------------------------------------------------
# The wordmark: "chirpz" in a heavy face, lowercase, warm white with a dark keyline, sitting on the record's grooves.
# The i's dot is a small record with an orange label.
# ------------------------------------------------------------------------------------------------------------------
WORD = "chırpz"           # a dotless i: the dot is drawn as a record
WORD_SQUEEZE = 0.86
WORD_TRACK = 0.03              # gap between letters, as a share of the x-height


def wordmark_image(xh=WORD_XH):
    """Returns (RGBA image at 1x, the x of the i's centre, the x-height's top y, the baseline y), all in the image."""
    K3 = 3
    f = ImageFont.truetype(FONT_ARCHIVO, 600)
    glyphs = []
    for ch in WORD:
        m = Image.new("L", (900, 1000), 0)
        ImageDraw.Draw(m).text((100, 700), ch, font=f, fill=255, anchor="ls")
        bb_ = m.getbbox()
        glyphs.append((m.crop(bb_), 700 - bb_[3]))
    ref_h = glyphs[0][0].height                                   # the 'c' sets the x-height
    sv = xh * K3 / ref_h
    pad = 10 * K3
    items, x = [], float(pad)
    top, desc = 0, 0
    for ch, (g, below) in zip(WORD, glyphs):
        gw, gh = max(1, int(round(g.width * sv * WORD_SQUEEZE))), max(1, int(round(g.height * sv)))
        gi = g.resize((gw, gh), Image.LANCZOS)
        b = int(round(below * sv))
        items.append((ch, gi, x, b))
        top = max(top, gh + b)
        desc = max(desc, -b)
        x += gw + xh * K3 * WORD_TRACK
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
    # warm white, a touch brighter at the top of each letter, with a dark keyline so it reads on the grooves
    yy = np.mgrid[0:ch_, 0:cw][0].astype(np.float32)
    t = np.clip((yy - xtop) / max(1, base_y - xtop), 0, 1)
    hi, lo = np.array((252, 250, 244), np.float32), np.array((214, 206, 192), np.float32)
    rgb = hi[None, None, :] * (1 - t[..., None]) + lo[None, None, :] * t[..., None]
    a = np.asarray(letters, np.float32)
    edge = np.asarray(letters.filter(ImageFilter.MaxFilter(2 * K3 + 1)), np.float32)
    out_a = np.maximum(a, edge)
    keyline = np.array((8, 8, 10), np.float32)
    w_ = (a / 255.0)[..., None]
    rgb = rgb * w_ + keyline[None, None, :] * (1 - w_)
    big = Image.fromarray(np.concatenate([np.clip(rgb, 0, 255), out_a[..., None]], -1).astype(np.uint8), "RGBA")
    img = downsample(big, cw // K3, ch_ // K3)
    return img, i_cx / K3, xtop / K3, base_y / K3


def vinyl(big, cx, cy, r, label_r, seed=9, rot=-38.0, sheen=1.0):
    """A record from above (RGBA, big x big at the caller's scale): black vinyl with concentric grooves, the gaps
    between tracks, the room's light caught across the grooves in two opposite wedges, an orange label."""
    yy, xx = np.mgrid[0:big, 0:big].astype(np.float32)
    dx, dy = xx - cx, yy - cy
    rr = np.sqrt(dx * dx + dy * dy)
    ang = np.arctan2(dy, dx)
    rn = rr / r
    rng = np.random.default_rng(seed)
    rings = rng.normal(0, 1, 8192).astype(np.float32)
    idx = np.clip((rn * 8000).astype(np.int32), 0, 8191)
    groove = rings[idx]
    gaps = np.zeros_like(rn)
    for g in (0.52, 0.63, 0.74, 0.86):                       # the smooth bands between tracks
        gaps += np.exp(-((rn - g) / 0.006) ** 2)
    wedge = sum(np.clip(np.cos(ang - math.radians(rot + o)), 0, 1) ** 14 for o in (0.0, -112.0))   # two lights, up left and right
    b = 18 + 5.0 * groove * (1 - gaps) - 7 * gaps
    b += sheen * wedge * (58 + 22 * groove * (1 - gaps)) * (0.35 + 0.65 * np.clip((rn - label_r / r) / 0.3, 0, 1))
    b += 10 * np.clip((rn - 0.975) / 0.025, 0, 1)            # the rolled edge
    rgb = np.stack([b, b, b * 1.06], -1)
    lab = rn < label_r / r
    lab_rgb = np.array(LABEL, np.float32)[None, None, :] * (0.92 + 0.10 * np.cos(ang - math.radians(-135)))[..., None]
    lab_rgb = np.where((np.abs(rn - label_r / r * 0.93) < 0.004)[..., None], lab_rgb * 0.82, lab_rgb)   # a printed ring
    rgb = np.where(lab[..., None], lab_rgb, rgb)
    rgb = np.where((np.abs(rn - label_r / r) < 0.005)[..., None], rgb * 0.6, rgb)                       # label edge
    a = np.clip((r - rr) * 1.2, 0, 1) * 255
    return Image.fromarray(np.concatenate([np.clip(rgb, 0, 255), a[..., None]], -1).astype(np.uint8), "RGBA")


def record_dot(im, cx, cy, r):
    """The i's dot: a small record with its label, its spindle hole and a glint."""
    k = 6
    size = int(r * 2 + 8)
    big = vinyl(size * k, size * k / 2, size * k / 2, r * k, r * k * 0.36, seed=4, sheen=1.4)
    d = ImageDraw.Draw(big)
    c = size * k / 2
    d.ellipse([c - r * k * 0.07, c - r * k * 0.07, c + r * k * 0.07, c + r * k * 0.07], fill=(8, 8, 10, 255))
    d.ellipse([c - r * k - k, c - r * k - k, c + r * k + k, c + r * k + k], outline=(8, 8, 10, 255), width=int(1.6 * k))
    small = downsample(big, size, size)
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([cx - r + 1, cy - r + 2, cx + r + 1, cy + r + 2], fill=(0, 0, 0, 150))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(1.5)))
    im.alpha_composite(small, (int(round(cx - size / 2)), int(round(cy - size / 2))))


def brushed(w, h, seed=5):
    """Fine horizontal brushing on the graphite: long faint streaks."""
    rng = np.random.default_rng(seed)
    small = rng.normal(0, 1, (h, max(2, w // 60))).astype(np.float32)
    return np.asarray(Image.fromarray(small).resize((w, h), Image.BILINEAR), np.float32) * 2.2

def enclosure(im, x0, y0, w, h, top, bot, radius=24, grain=None, seed=1, edge=(60, 26, 12, 235), hl=(255, 236, 200, 90),
              shadow=170, noise=1.0, tint=(1.0, 0.62, 0.40)):
    """Rounded box: soft drop shadow, body (grain when given, tinted), a faint top-left edge light."""
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 4, y0 + 7, x0 + w + 4, y0 + h + 7], radius=radius, fill=(0, 0, 0, shadow))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(8)))
    body = np.array(linear(w, h, top, bot, 62), np.float32)
    rng = np.random.default_rng(seed)
    body += rng.normal(0, noise, (h, w)).astype(np.float32)[..., None]
    if grain is not None:
        body += grain[..., None] * np.array(tint, np.float32)[None, None, :]
    body_im = Image.fromarray(np.clip(body + 0.5, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    im.paste(body_im, (x0, y0), m)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([x0, y0, x0 + w - 1, y0 + h - 1], radius=radius, outline=edge, width=2)
    hlim = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(hlim).rounded_rectangle([x0 + 2, y0 + 2, x0 + w - 3, y0 + h - 3], radius=radius - 2, outline=hl, width=2)
    hm = Image.new("L", im.size, 0)
    ImageDraw.Draw(hm).polygon([(x0, y0), (x0 + w * 0.8, y0), (x0, y0 + h * 0.6)], fill=255)
    hlim.putalpha(ImageChops.multiply(hlim.getchannel("A"), hm.filter(ImageFilter.GaussianBlur(40))))
    im.alpha_composite(hlim)
    # a clear-coat sheen down the lit side
    sheen = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sheen).rounded_rectangle([x0 + w * 0.06, y0 + 14, x0 + w * 0.20, y0 + h - 14], radius=30, fill=(255, 230, 200, 26))
    sm = Image.new("L", im.size, 0)
    sm.paste(m, (x0, y0))
    sheen.putalpha(ImageChops.multiply(sheen.getchannel("A"), sm))
    im.alpha_composite(sheen.filter(ImageFilter.GaussianBlur(18)))
    return m


def side_jack(im, x, y, left, h=46):
    """A jack on the box side, seen edge-on: a black block standing out past the edge, a sliver of chrome at the nut."""
    w = 13
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    yy, xx = np.mgrid[0:h * SS, 0:w * SS].astype(np.float32)
    u = xx / (w * SS) if left else 1 - xx / (w * SS)
    b = 20 + 30 * np.sin(np.clip(u, 0, 1) * math.pi * 0.8) + 16 * np.cos((yy / (h * SS) - 0.2) * math.pi)
    arr = np.clip(np.stack([b, b, b * 1.04], -1), 0, 255)
    m = Image.new("L", big.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w * SS - 1, h * SS - 1], radius=4 * SS, fill=255)
    big = Image.fromarray(arr.astype(np.uint8), "RGB").convert("RGBA")
    big.putalpha(m)
    ImageDraw.Draw(big).line([(3 * SS, SS), (w * SS - 3 * SS, SS)], fill=(120, 120, 126, 200), width=SS)
    nut = downsample(big, w, h)
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    x0 = x - w + 5 if left else x - 5
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 2, y - h // 2 + 4, x0 + w + 2, y + h // 2 + 4], radius=3, fill=(0, 0, 0, 130))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(3)))
    im.alpha_composite(nut, (x0, y - h // 2))


def crate_mark(d, cx, cy, s, col, fill):
    """Our record crate: an open slatted box seen from the front, a record peeking out."""
    w, h = 26 * s, 17 * s
    d.ellipse([cx - 9 * s, cy - h / 2 - 9 * s, cx + 9 * s, cy - h / 2 + 9 * s], outline=rgba(col), width=max(1, int(1.6 * s)))
    d.ellipse([cx - 2.4 * s, cy - h / 2 - 2.4 * s, cx + 2.4 * s, cy - h / 2 + 2.4 * s], fill=rgba(col))
    d.rectangle([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], fill=rgba(fill), outline=rgba(col), width=max(1, int(1.8 * s)))
    for k in (-1, 1):
        d.line([(cx + k * w / 6, cy - h / 2), (cx + k * w / 6, cy + h / 2)], fill=rgba(col), width=max(1, int(1.4 * s)))
    d.line([(cx - w / 2, cy), (cx + w / 2, cy)], fill=rgba(col), width=max(1, int(1.2 * s)))




def pinstripe(im, x0, y0, w, h, inset=11, radius=14):
    """A thin orange line round the face."""
    ov = Image.new("RGBA", (W * SS, HT * SS), (0, 0, 0, 0))
    ImageDraw.Draw(ov).rounded_rectangle([(x0 + inset) * SS, (y0 + inset) * SS, (x0 + w - inset) * SS, (y0 + h - inset) * SS],
                                         radius=radius * SS, outline=rgba(ORANGE_INK, 170), width=int(1.2 * SS))
    im.alpha_composite(downsample(ov, W, HT))


def sunk_record(im, face_mask, x0, y0):
    """The record half sunk into the lower face: drawn at 2x, clipped to the face, with a dark recess round it."""
    k = 2
    cx, cy = REC_C
    span = REC_R + 8
    size = 2 * span
    big = vinyl(size * k, span * k, span * k, REC_R * k, LABEL_R * k, seed=21)
    rec = downsample(big, size, size)
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    rim = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(rim).ellipse([cx - REC_R - 5, cy - REC_R - 3, cx + REC_R + 5, cy + REC_R + 7], fill=(0, 0, 0, 170))
    lay.alpha_composite(rim.filter(ImageFilter.GaussianBlur(4)))
    lay.alpha_composite(rec, (cx - span, cy - span))
    m = Image.new("L", im.size, 0)
    m.paste(face_mask, (x0, y0))
    lay.putalpha(ImageChops.multiply(lay.getchannel("A"), m))
    im.alpha_composite(lay)
    d = ImageDraw.Draw(im, "RGBA")
    d.arc([cx - REC_R - 1, cy - REC_R - 1, cx + REC_R + 1, cy + REC_R + 1], 205, 335, fill=(255, 255, 255, 34), width=1)


def draw_face(im):
    x0, y0, w, h = FACE_X, FACE_Y, FACE_W, FACE_H
    cx = x0 + w / 2
    fm = enclosure(im, x0, y0, w, h, BODY_HI, BODY_LO, radius=20, grain=brushed(w, h, 11), seed=11, edge=(8, 8, 10, 240),
                   hl=(255, 250, 240, 70), tint=(1.0, 1.0, 1.06))
    sunk_record(im, fm, x0, y0)
    pinstripe(im, x0, y0, w, h)
    for jy in JACK_L:
        side_jack(im, x0, jy, True)
    for k, jy in enumerate(JACK_R):
        side_jack(im, x0 + w, jy, False, h=30 if k == 0 else 46)
    d = ImageDraw.Draw(im, "RGBA")
    lab = mont(16, "SemiBold")
    small = mont(14, "SemiBold")
    rows = ((("GRAB", CREAM), ("PATTERN", ORANGE_INK), ("FILL", CREAM)),
            (("CUE", CREAM), ("REACH", ORANGE_INK), ("BEAT", CREAM)),
            (("HOLD", CREAM), ("RATE", ORANGE_INK), ("DECK", CREAM)))
    for r, (ky, ndy, f) in enumerate(((K1Y, NAME_DY1, lab), (K2Y, NAME_DY2, lab), (K3Y, NAME_DY3, small))):
        for col, (name, ink) in enumerate(rows[r]):
            tracked(d, (COLS[col], ky + ndy), name, f, rgba(ink), track=0.7)
    note = font(FONT_SEMI, 13)
    tracked(d, (COLS[1] - KNOB / 2 - 2, K2Y + 24), "TAP", note, rgba(CREAM_DIM), track=0.4, anchor="rm")
    tracked(d, (COLS[1] + KNOB / 2 + 2, K2Y + 24), "PULL", note, rgba(CREAM_DIM), track=0.4, anchor="lm")
    tracked(d, (COLS[0] - KNOB3 / 2 - 4, K3Y + 2), "LIVE", note, rgba(CREAM_DIM), track=0.4, anchor="rm")
    tracked(d, (COLS[0] + KNOB3 / 2 + 4, K3Y + 2), "KEEP", note, rgba(CREAM_DIM), track=0.4, anchor="lm")
    # the wordmark on the grooves, the i's dot a record
    wm, icx, xtop, base = wordmark_image()
    wx = int(cx - wm.width / 2)
    wy = int(WORD_BASE - base)
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    sh.alpha_composite(wm, (wx + 2, wy + 3))
    shadow = Image.new("RGBA", im.size, (0, 0, 0, 0))
    shadow.putalpha(sh.getchannel("A").point(lambda v: v * 0.6))
    im.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(2)))
    im.alpha_composite(wm, (wx, wy))
    record_dot(im, wx + icx, wy + xtop - 13, 10.5)
    d = ImageDraw.Draw(im, "RGBA")
    # footswitch captions and the maker's mark, printed on the record's label
    cf = mont(16, "Bold")
    tracked(d, (COLS[0], FS_LABEL_Y), "SCRATCH", cf, rgba(CREAM), track=1.2)
    tracked(d, (COLS[2], FS_LABEL_Y), "BYPASS", cf, rgba(CREAM), track=1.2)
    crate_mark(d, COLS[1], FS_Y + 5, 0.78, LABEL_INK, mix(LABEL, LABEL_INK, 0.15))
    tracked(d, (COLS[1], FS_Y + 23), "GREASYCRATEZ", font(FONT_SEMI, 14), rgba(LABEL_INK, 240), track=1.4)


# MORE: the rest of the deck, the fader and the clock
#   item: (kind, name, param, caption, range words or LED colour)
HID_COLS = [
    dict(title="DECK", ink=CREAM, strip="knob_hs.png",
         items=[("pill", "SNAP", "Snap", "the needle finds the hit", AMBER_LED),
                ("knob", "PITCH", "Pitch", "the pitch fader", ("-8 %", "+8 %")),
                ("knob", "SPEED", "Speed", "33, 45 or 78", ("33", "78")),
                ("knob", "FEEL", "Feel", "a human hand", ("ROBOT", "LOOSE"))]),
    dict(title="FADER", ink=ORANGE_INK, strip="knob_ho.png",
         items=[("knob", "CURVE", "Curve", "how sharp a cut is", ("HARD", "SOFT")),
                ("pill", "HAMSTER", "Hamster", "the fader turned round", AMBER_LED),
                ("knob", "TONE", "Tone", "the scratch's EQ", ("DARK", "THIN")),
                ("knob", "END", "End", "how a fill finishes", ("CUT", "SPIN"))]),
    dict(title="TIMING", ink=CREAM, strip="knob_hs.png",
         items=[("knob", "QUANTIZE", "Quantize", "where SCRATCH comes in", ("1/16", "BAR")),
                ("knob", "SWING", "Swing", "the hand swings", ("50 %", "75 %")),
                ("knob", "WIDTH", "Width", "the scratch's stereo", ("MONO", "WIDE")),
                ("knob", "LEVEL", "Level", "the output", ("OFF", "+4 dB"))]),
]
MORE_NOTES = ["FILL scratches the end of every few bars. SCRATCH keeps the hand on, from the next QUANTIZE step.",
              "The record is the last GRAB of your track. CUE drops the needle, HOLD keeps that record on.",
              "PATTERN picks the scratch, REACH how far the record moves, RATE how fast the hand plays."]


def hidden_panel(im):
    """The right part: a black felt slipmat, an orange edge line, three columns of four."""
    x0, y0, w, h = HID_X, FACE_Y, HID_W, FACE_H
    enclosure(im, x0, y0, w, h, HID_TOP, HID_BOT, radius=20, seed=23, edge=(4, 4, 6, 255), hl=(255, 250, 240, 36),
              shadow=190, noise=2.2)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([x0 + 8, y0 + 8, x0 + w - 9, y0 + h - 9], radius=14, outline=rgba(ORANGE_INK, 90), width=1)
    head = mont(17, "Bold")
    lab = mont(16, "Bold")
    note = font(FONT_SEMI, 15)
    for col, spec in enumerate(HID_COLS):
        cx = HCOLS[col]
        tracked(d, (cx, 30), spec["title"], head, rgba(spec["ink"]), track=4.0)
        for item, ty in enumerate(HID_TY):
            kind, name, param, cap, ends = spec["items"][item]
            tracked(d, (cx, ty), cap, note, rgba(CREAM_DIM), track=1.0)
            if kind == "knob":
                ky = ty + 8 + HKNOB // 2
                tracked(d, (cx, ty + 73), name, lab, rgba(CREAM), track=0.8)
                for sgn, word, anc in ((-1, ends[0], "rm"), (1, ends[1], "lm")):
                    tracked(d, (cx + sgn * (HKNOB / 2 + 3), ky + 16), word, note, rgba(CREAM_SOFT), track=0.5, anchor=anc)
    for dx in ((HCOLS[0] + HCOLS[1]) // 2, (HCOLS[1] + HCOLS[2]) // 2):          # dotted dividers
        for yy in range(50, 512, 9):
            d.ellipse([dx - 1, yy, dx + 1, yy + 2], fill=rgba(ORANGE_INK, 60))
    for xx in range(x0 + 26, x0 + w - 24, 9):
        d.ellipse([xx, 524, xx + 2, 526], fill=rgba(ORANGE_INK, 60))
    for i, t in enumerate(MORE_NOTES):
        tw = text_width(t, font(FONT_MED, 16), 0.3)
        if tw > w - 40:
            sys.exit("make_skin: a MORE note is %d px wide, the panel holds %d: %s" % (tw, w - 40, t))
        tracked(d, (x0 + w / 2, 546 + i * 25), t, font(FONT_MED, 16), rgba(CREAM_SOFT), track=0.3)


def draw_pedal_tab():
    im = Image.new("RGBA", (W, HT), BG_BOT + (255,))
    im.alpha_composite(linear(W, HT, BG_TOP, BG_BOT, 90).convert("RGBA"))
    draw_face(im)
    hidden_panel(im)
    return im


# ------------------------------------------------------------------------------------------------------------------
# Widgets
# ------------------------------------------------------------------------------------------------------------------
def face_widgets(hidden=True):
    """PEDAL tab (both sub-tabs show the same screen)."""
    wg = []
    rows = (((K1Y, KNOB, PDY1), (("Grab", "knob_silver.png", "l"), ("Pattern", "knob_orange.png", "a"), ("Fill", "knob_silver.png", "l"))),
            ((K2Y, KNOB, PDY2), (("Cue", "knob_silver.png", "l"), ("Reach", "knob_orange.png", "l"), ("Beat", "knob_silver.png", "l"))),
            ((K3Y, KNOB3, PDY3), (None, ("Rate", "knob_orange3.png", "l"), ("Deck", "knob_silver3.png", "l"))))
    for (ky, size, pdy), items in rows:
        for col, it in enumerate(items):
            if it is None:
                continue
            p, strip, vtag = it
            wd = dict(kind="knob", param=p, cx=COLS[col], cy=ky, size=size, strip=strip, pdy=pdy, vtag=vtag)
            if p in ("Pattern", "Fill"):
                wd.update(cw=WIDE_CELL, pw=WIDE_PILL)
            wg.append(wd)
    wg.append(dict(kind="lever", param="Hold", cx=COLS[0], cy=K3Y, size=KNOB3))
    wg.append(dict(kind="led", param="Scratch", cx=COLS[0], cy=LED_Y, size=LEDS, strip="led_amber.png", frames=2))
    wg.append(dict(kind="led", param="Engage", cx=COLS[2], cy=LED_Y, size=LEDS, strip="led_red.png", frames=2))
    wg.append(dict(kind="stomp", param="Scratch", cx=COLS[0], cy=FS_Y, size=FS))
    wg.append(dict(kind="stomp", param="Engage", cx=COLS[2], cy=FS_Y, size=FS))
    if hidden:
        for col, spec in enumerate(HID_COLS):
            for item, ty in enumerate(HID_TY):
                kind, name, param, cap, ends = spec["items"][item]
                cy = ty + 8 + HKNOB // 2
                if kind == "knob":
                    wg.append(dict(kind="knob", param=param, cx=HCOLS[col], cy=cy, size=HKNOB, strip=spec["strip"], pdy=HID_PDY,
                                   vtag="l", cw=HCELL_W))
                else:
                    wg.append(dict(kind="pill", param=param, idx=1, n=1, x=HCOLS[col] - HPILL_W // 2, y=ty + 8,
                                   w=HPILL_W, h=HPILL_H, img="pill_" + param.lower().replace(" ", "_"), text=name, led=ends))
    return wg
# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
FONT_NAME = "Titillium Web"


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", text=None, handle="Data"):
    pairs = [("version", 1),
             ("textStyle", obj(("version", 1),
                               ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                               ("colour", colour), ("justification", just), ("case", "Original"))),
             ("type", kind), ("handleName", handle)]
    if text is not None:
        pairs.append(("text", text))
    return Obj(pairs)


def focus_child(w, h, accent=(255, 255, 255)):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(accent)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts(overlay, qlink=True, double_click=True):
    a = []
    if qlink:
        a.append(action("Mouse Down", "Q-Link", "Data", ""))
    if double_click:
        a.append(action("Double Click", "Show Overlay", "Data", overlay))
    a.append(action("Enter Pressed", "Show Overlay", "Data", overlay))
    return a


def vcolour(tag):
    return AMBER if tag == "a" else CREAM


def knob_cell_name(wd):
    return "knob_%s_%d_%d_%s_%d_%d" % (wd["strip"].split(".")[0], wd["size"], wd["pdy"], wd["vtag"], wd.get("cw", CELL_W),
                                       wd.get("pw", PILL_W))


def knob_cell_def(wd):
    """Knob + value readout. The cell is the knob plus a value strip below it (the printed name is in the background).
    A choice knob (GRAB, PATTERN, FILL, ...) opens the menu overlay; the rest the knob overlay."""
    size, pdy, pw = wd["size"], wd["pdy"], wd.get("pw", PILL_W)
    w, h = wd.get("cw", CELL_W), size + pdy + VAL_H
    kx = (w - size) // 2
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(wd["strip"], 127), "%d 0 %d %d" % (kx, size, size), "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(vcolour(wd["vtag"])), 17.0),
                      "%d %d %d %d" % ((w - pw) // 2, size + pdy, pw, VAL_H), "No", "Show", "Always")]
    return component_definition(acts("knob overlay"), children, "00000000")


def widget_box(wd):
    k = wd["kind"]
    if k == "knob":
        cw = wd.get("cw", CELL_W)
        return wd["cx"] - cw // 2, wd["cy"] - wd["size"] // 2, cw, wd["size"] + wd["pdy"] + VAL_H
    if k == "lever":                    # the lever's cell runs down over its name, as tall as a knob cell (even Q-Link gaps)
        s = wd["size"]
        return wd["cx"] - s // 2, wd["cy"] - s // 2, s, s + PDY3 + VAL_H
    if k in ("stomp", "button", "led"):
        s = wd["size"]
        return wd["cx"] - s // 2, wd["cy"] - s // 2, s, s
    return wd["x"], wd["y"], wd["w"], wd["h"]


def build_tui(face, cell_defs):
    defs = list(cell_defs.items())
    bgc = "ff0e0d0d"
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))
    defs.append(("menu overlay", overlay_component("MenuOverlay", menu_overlay_data(), bgc)))

    def children_for(widgets):
        ch = []
        for wd in widgets:
            p = wd["param"]
            remap = [("Data", H(p))]
            k = wd["kind"]
            x, y, w, h = widget_box(wd)
            if k == "knob":
                ch.append(entry(p, knob_cell_name(wd), obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (x, y, w, h), "Yes", "Hide", "Always", remap=remap))
            elif k == "pill":
                ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", 1, 1),
                                "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=remap))
            elif k == "lever":
                ch.append(entry(p, "Button", button_data("lever_on.png", "lever_off.png", 1, 1), "%d %d %d %d" % (x, y, w, h), "No",
                                "Hide", "Always", remap=remap))
            elif k == "stomp":
                ch.append(entry(p, "Button", button_data("stomp_on.png", "stomp_off.png", 1, 1), "%d %d %d %d" % (x, y, w, h), "No",
                                "Hide", "Always", remap=remap))
            elif k == "led":
                strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                            ("numFrames", wd["frames"]), ("handleName", "Data"))
                ch.append(entry(p + " led", "Image", strip, "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=remap))
        return ch

    tabs = []
    for name, fk, sub, rects in (("PEDAL", 0, 0, pedal_qrects()), ("MORE", 0, 1, hidden_qrects())):
        tabs.append(obj(("version", 1), ("tabName", name), ("fnKeyIndex", fk), ("fnKeySubIndex", sub),
                        ("componentDefinition", component_definition([], children_for(face), bgc, bg_image="bg_pedal.png")),
                        ("qlinkBoundsData", rects)))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs.append(obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 1), ("fnKeySubIndex", 0),
                    ("componentDefinition", component_definition([], bchildren, bgc, bg_image="bg_bent.png")),
                    ("qlinkBoundsData", brects)))
    replacements = []
    for n, ch in CHOICES.items():
        replacements.append(obj(("key", H(n)), ("value", list(ch))))
    for n in BOOLS:
        if n not in CHOICES:
            replacements.append(obj(("key", H(n)), ("value", ["Off", "On"])))
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


# Q-Link columns (one bank per column, Bank Direction "Column": each column read top to bottom)
FACE_COLS = [["Grab", "Cue", "Hold"], ["Pattern", "Reach", "Rate"], ["Fill", "Beat", "Deck"], ["Scratch", "Engage"]]
HID_QCOLS = [[it[2] for it in spec["items"]] for spec in HID_COLS]


def pedal_qrects():
    """One frame per column of the face, round its three controls; they end above the record. The fourth is the
    footswitch strip."""
    rects = ["%d %d %d %d" % (cx - QHALF, COL_TOP, 2 * QHALF, COL_BOT - COL_TOP) for cx in COLS]
    l, r = COLS[0] - FS // 2 - 10, COLS[2] + FS // 2 + 10
    t, btm = LED_Y - LEDS // 2 - 4, FS_Y + FS // 2 + 4
    return rects + ["%d %d %d %d" % (l, t, r - l, btm - t)]


def hidden_qrects():
    """One frame per column, the same gap on every side of the column's controls (the SDK validator's even-gap rule)."""
    rects = []
    for cx in HCOLS:
        boxes = [widget_box(wd) for wd in face_widgets() if abs((widget_box(wd)[0] + widget_box(wd)[2] / 2) - cx) < 2]
        l, t = min(b[0] for b in boxes), min(b[1] for b in boxes)
        r, btm = max(b[0] + b[2] for b in boxes), max(b[1] + b[3] for b in boxes)
        rects.append("%d %d %d %d" % (l - HID_GAP, t - HID_GAP, r - l + 2 * HID_GAP, btm - t + 2 * HID_GAP))
    return rects


def build_qlinks():
    def qmap_cols(cols):
        """Column c of the 4 x 4 grid, read top to bottom (Q-Links 13, 9, 5, 1 for the first)."""
        m = {}
        for c, params in enumerate(cols):
            for r, p in enumerate(params):
                m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    entries = [obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap_cols(FACE_COLS))),
               obj(("Tab", 1), ("SubTab", 2), ("Bank Direction", "Column"), ("Q-Links", qmap_cols(HID_QCOLS))),
               obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "Column"),
                   ("Q-Links", qmap_cols(bent_spec.qlink_columns(bent_spec.SPEC))))]
    prog = qmap_cols([["Pattern", "Reach", "Rate", "Grab"], ["Cue", "Fill", "Beat", "Deck"],
                      ["Speed", "Pitch", "Curve", "End"], ["Scratch", "Engage", "Hold", "Level"]])
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", prog))


# ------------------------------------------------------------------------------------------------------------------
# Previews
# ------------------------------------------------------------------------------------------------------------------
DEMO = {"Level": 100, "Grab": 1, "Cue": 0, "Hold": 0, "Pattern": 3, "Reach": 80, "Rate": 1, "Fill": 2, "Beat": 80,
        "Deck": 100, "Scratch": 0, "Engage": 1, "Snap": 1, "Pitch": 64, "Speed": 0, "Feel": 16, "Curve": 1, "Hamster": 0,
        "Tone": 64, "End": 0, "Quantize": 2, "Swing": 0, "Width": 127}
KNOB_RANGE = {}
DEMO_TEXT = {"Level": "+0.0 dB", "Cue": "0 %", "Reach": "185 ms", "Beat": "-3.9 dB", "Deck": "+0.0 dB", "Pitch": "+0.0 %",
             "Feel": "13 %", "Tone": "Flat", "Swing": "50 %", "Width": "100 %"}


def norm_of(p):
    v = DEMO.get(p, 0)
    if p in CHOICES:
        return v / max(1, len(CHOICES[p]) - 1)
    if p in BOOLS:
        return float(v)
    lo, hi = KNOB_RANGE.get(p, (0, 127))
    return (v - lo) / (hi - lo)


def render_preview(bg, widgets, assets, qrects=()):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 17)
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        x, y, w, h = widget_box(wd)
        if k == "knob":
            s = wd["size"]
            fi = int(round(norm_of(p) * 126))
            im.alpha_composite(frame(assets[wd["strip"]], fi, 127), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            txt = DEMO_TEXT.get(p) or (CHOICES[p][DEMO.get(p, 0)] if p in CHOICES else str(DEMO.get(p, "")))
            tracked(d, (wd["cx"], y + s + wd["pdy"] + VAL_H / 2), txt, vf, rgba(vcolour(wd["vtag"])), track=0.5)
        elif k == "pill":
            on = norm_of(p) >= 0.5
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (x, y))
        elif k == "lever":
            im.alpha_composite(assets["lever_on.png" if norm_of(p) >= 0.5 else "lever_off.png"], (x, y))
        elif k == "stomp":
            im.alpha_composite(assets["stomp_on.png" if norm_of(p) >= 0.5 else "stomp_off.png"], (x, y))
        elif k == "led":
            n = wd["frames"]
            im.alpha_composite(frame(assets[wd["strip"]], int(round(norm_of(p) * (n - 1))), n), (x, y))
    for qr in qrects:
        x, y, w, h = map(int, qr.split())
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


# ------------------------------------------------------------------------------------------------------------------
def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    if names != PARAMS:
        for i, (a, b) in enumerate(zip(names, PARAMS)):
            if a != b:
                sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(PARAMS)))
    for p in params:
        if p["name"] in MENU_PARAMS:
            if not p.get("choices"):
                sys.exit('make_skin: "%s" should list its choices in params.json' % p["name"])
            CHOICES[p["name"]] = list(p["choices"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--marker-font", default="sedgwick", help="sedgwick (ships) or a path to a font for mock-ups only")
    a = ap.parse_args()
    if a.marker_font != "sedgwick":
        bent_board.set_marker_font("slopdogz", a.marker_font)
    check_params(a.params)
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    save("knob_silver.png", knob_strip(KNOB, SILVER_BASE, SILVER_LIT, pointer=(24, 22, 22)))
    save("knob_orange.png", knob_strip(KNOB, ORANGE_BASE, ORANGE_LIT))
    save("knob_silver3.png", knob_strip(KNOB3, SILVER_BASE, SILVER_LIT, pointer=(24, 22, 22)))
    save("knob_orange3.png", knob_strip(KNOB3, ORANGE_BASE, ORANGE_LIT))
    save("knob_hs.png", knob_strip(HKNOB, SILVER_BASE, SILVER_LIT, pointer=(24, 22, 22)))
    save("knob_ho.png", knob_strip(HKNOB, ORANGE_BASE, ORANGE_LIT))
    save("stomp_off.png", stomp(FS))
    save("stomp_on.png", stomp(FS, pressed=True))
    save("led_amber.png", led_strip(LEDS, [None, AMBER_LED]))
    save("led_red.png", led_strip(LEDS, [None, RED_LED]))
    lever = small_lever_strip(KNOB3, [-1, 1])
    for k, nm in ((0, "lever_off.png"), (1, "lever_on.png")):
        cell = Image.new("RGBA", (KNOB3, KNOB3 + PDY3 + VAL_H), (0, 0, 0, 0))
        cell.alpha_composite(frame(lever, k, 2), (0, 0))
        save(nm, cell)
    for wd in face_widgets():
        if wd["kind"] == "pill":
            momentary = False
            save(wd["img"] + "_on.png", pill_button(wd["text"], not momentary, wd["w"], wd["h"], CREAM, led=wd.get("led")))
            save(wd["img"] + "_off.png", pill_button(wd["text"], False, wd["w"], wd["h"], CREAM, led=wd.get("led")))

    def slot_img(pw):
        big = Image.new("RGBA", (pw * SS, VAL_H * SS), (0, 0, 0, 0))
        dd = ImageDraw.Draw(big)
        dd.rounded_rectangle([0, 0, pw * SS - 1, VAL_H * SS - 1], radius=VAL_H * SS // 2, fill=(4, 4, 6, 170))
        dd.arc([0, 0, pw * SS - 1, VAL_H * SS - 1], 195, 345, fill=(0, 0, 0, 110), width=SS)
        return downsample(big, pw, VAL_H)

    bg_pedal = draw_pedal_tab()
    # Value slots are printed into the background (an Image widget under the value label was not drawn on the MPC)
    for wd in face_widgets():
        if wd["kind"] == "knob":
            pw = wd.get("pw", PILL_W)
            x = wd["cx"] - pw // 2
            y = wd["cy"] - wd["size"] // 2 + wd["size"] + wd["pdy"]
            bg_pedal.alpha_composite(slot_img(pw), (x, y))
            ImageDraw.Draw(bg_pedal, "RGBA").line([(x + 8, y + VAL_H), (x + pw - 8, y + VAL_H)], fill=(255, 245, 230, 30), width=1)
    bg_pedal.convert("RGB").save(os.path.join(a.out, "bg_pedal.png"), optimize=True)

    # BENT page: the circuit-bent board (tools/bent_board.py + tools/bent_spec.py)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    cell_defs = {}
    for wd in face_widgets():
        if wd["kind"] == "knob":
            cell_defs.setdefault(knob_cell_name(wd), knob_cell_def(wd))
    tui = build_tui(face_widgets(), cell_defs)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(tui) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        for name, qr in (("PEDAL", pedal_qrects()), ("MORE", hidden_qrects())):
            render_preview(bg_pedal, face_widgets(), assets, qr).convert("RGB").save(os.path.join(a.preview, "Chirpz - %s.png" % name))
        render_preview(bg_pedal, face_widgets(), assets).convert("RGB").save(os.path.join(a.preview, "Chirpz - PEDAL (clean).png"))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Chirpz - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
