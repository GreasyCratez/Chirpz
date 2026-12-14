"""bent_spec.py - Chirpz's BENT page: the scratch pedal's DSP board after a circuit bender got to it (drawn by
tools/bent_board.py, the family's shared board; this file only says what is on Chirpz's board).

The board is a small DSP pedal: a DSP chip runs the deck, the hand and the fader, an SDRAM holds the record (the ring
the track is written into), a microcontroller keeps the clock and steps the pattern, a crystal clocks the DSP, a
codec does the converters, a filter cap smooths the platter's speed, a Hall sensor reads the fader and an op-amp is
the phono-style preamp. The bends:
  WOW      a trimpot across the crystal                  -> the clock wobbles: the record's pitch wows
  SKIP     a bodge wire across two SDRAM address lines   -> reads jump: the needle skips grooves
  DRAG     the platter filter cap swapped for a big one  -> strokes lag behind the hand, the motor is weak
  GRIT     low data lines of the SDRAM lifted            -> the record loses bits and rate
  STATIC   a screw head wired to the preamp input        -> crackle that follows the record's speed
  BOUNCE   the fader sensor's debounce cap pulled        -> the fader's contacts chatter at every cut
  FLIP     three taped jumpers on the direction lines    -> Stock, Reverse, Ping-Pong
  BEND     the toggle that switches all of it in (down = the stock pedal)
Teal solder mask, a turntable in the copper (plinth, platter, record grooves, tonearm, pitch fader), REV GC-76.

Q-Links in COLUMNS (the house direction): left column (bank 1) Wow, Skip, Drag, Grit; right column (bank 2)
Static, Bounce, Flip, BEND. The two-column layout, the teal mask and the turntable are registered here at import, so
bent_board.py stays identical to the master.
"""

import math

import bent_board as bb

# ---- Chirpz's own mask and mascot (added to the shared board's tables at import)
bb.MASKS.setdefault("teal", dict(sub=(4, 34, 36), pour=(10, 92, 96), hi=(16, 112, 116), hi2=(34, 142, 144),
                                 hatch=(30, 136, 138), panel=(3, 20, 22), line=(206, 236, 234), dim=(180, 220, 218),
                                 edge=(2, 22, 24), bevel=(28, 124, 126)))

_mascot_mask = bb.mascot_mask


def _turntable_mask(kind, x, y, s=1.0):
    """A turntable from above: the plinth, the platter with its strobe dots, a record with grooves and a label, the
    tonearm from its pivot to the headshell on the record, the pitch fader and the start button."""
    if kind != "turntable":
        return _mascot_mask(kind, x, y, s)
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    extras, dots = [], []

    def T(px, py):
        return (x + px * s, y + py * s)

    def ell(cx, cy, rx, ry, fill=255):
        a = T(cx, cy)
        bb._ell(d, a[0], a[1], rx * s, ry * s, fill)

    def rrect(x0, y0, x1, y1, r, fill=255):
        (ax, ay), (bx, by) = T(x0, y0), T(x1, y1)
        d.rounded_rectangle([bb.P(ax), bb.P(ay), bb.P(bx), bb.P(by)], radius=bb.P(r * s), fill=fill)

    rrect(0, 0, 250, 170, 14)                             # the plinth
    ell(104, 85, 76, 76, 0)                               # the gap round the platter
    ell(104, 85, 72, 72)                                  # the platter
    ell(104, 85, 64, 64, 0)                               # the record's edge
    ell(104, 85, 62, 62)
    for r in (54, 46, 38):                                # the gaps between tracks
        ell(104, 85, r, r, 0)
        ell(104, 85, r - 2, r - 2)
    ell(104, 85, 22, 22, 0)                               # the label
    ell(104, 85, 19, 19)
    ell(104, 85, 3, 3, 0)                                 # the spindle
    ell(214, 26, 14, 14, 0); ell(214, 26, 10, 10)         # the tonearm's pivot
    rrect(226, 74, 236, 150, 4, 0)                        # the pitch fader's slot
    rrect(220, 108, 242, 118, 3)                          # and its cap
    rrect(10, 140, 40, 160, 4, 0)                         # the start button
    for k in range(36):                                   # strobe dots round the platter (gold)
        a = 2 * math.pi * k / 36
        p = T(104 + math.cos(a) * 69, 85 + math.sin(a) * 69)
        dots.append((p[0], p[1], 1.3 * s))
    extras.append(([T(214, 26), T(206, 100), T(164, 128)], 3.0))     # the tonearm (gold)
    extras.append(([T(158, 122), T(170, 134)], 6.0))                  # the headshell
    return m, extras, dots


bb.mascot_mask = _turntable_mask

# ---- the two-column layout (registered into the shared board at import) --------------------------------------
COL_X = (40, 962)                 # left / right column of panels
ROW_Y = (44, 186, 328, 470)       # the four panels of a column, top to bottom


def _slot_box(row, col):
    return COL_X[row], ROW_Y[col], bb.SLOT_W, bb.SLOT_H


def _qlink_rects():
    return ["%d %d %d %d" % (x - 6, ROW_Y[0] - 6, bb.SLOT_W + 12, ROW_Y[3] + bb.SLOT_H - ROW_Y[0] + 12) for x in COL_X]


bb.slot_box = _slot_box
bb.qlink_rects = _qlink_rects
bb.SLOT_X = list(COL_X)


def qlink_columns(spec):
    """The two Q-Link banks as columns, top to bottom (parameter names)."""
    return [[c["param"] for c in spec["top"]], [c["param"] for c in spec["bottom"]]]


LPAD = bb.SLOT_W + 14
RPAD = -14


def lpad(k):
    return (COL_X[0] + LPAD, ROW_Y[k] + bb.SLOT_H + 14)


def rpad(k):
    return (COL_X[1] + RPAD, ROW_Y[k] - 14)


# ---- the parts -------------------------------------------------------------------------------------------------
DSP = (500, 100)         # the DSP chip: deck, hand, fader
RAM = (720, 104)         # the SDRAM: the record (SKIP on its address lines, GRIT on its data lines)
MCU = (500, 214)         # the microcontroller: clock, pattern steps, the direction lines (FLIP)
XTAL = (660, 214)        # the DSP's crystal (WOW)
CODEC = (720, 300)       # the converters
FILT = (420, 334)        # the platter filter cap (DRAG): swapped for a big one
OPA = (560, 350)         # the preamp op-amp (STATIC's screw head on its input)
HALL = (446, 428)        # the fader's Hall sensor and its debounce (BOUNCE)
WOWP = (620, 252)        # WOW's trimpot across the crystal
TOUCH = (364, 214)       # STATIC's screw head


def parts(d, lyr):
    _ = lyr
    bb.dip(d, DSP[0], DSP[1], 14, 140, 48, ["DSP", "SCRATCH"], print_size=14)
    bb.silk_text(d, (DSP[0] - 92, DSP[1] - 14), "U1", 14)
    bb.dip(d, MCU[0], MCU[1], 14, 120, 44, ["MCU", "CLOCK"], print_size=14)
    bb.silk_text(d, (MCU[0] - 82, MCU[1] - 14), "U2", 14)
    bb.dip(d, RAM[0], RAM[1], 8, 96, 40, ["SDRAM", "RECORD"], print_size=13)
    bb.silk_text(d, (RAM[0] + 56, RAM[1] - 14), "U3", 14)
    bb.crystal(d, XTAL[0], XTAL[1], "22.579")
    bb.silk_text(d, (XTAL[0] - 30, XTAL[1] - 34), "Y1", 13)
    bb.dip(d, CODEC[0], CODEC[1], 8, 96, 40, ["CODEC"], print_size=13)
    bb.silk_text(d, (CODEC[0] + 56, CODEC[1] - 14), "U4", 14)
    bb.electrolytic(d, FILT[0], FILT[1], 20, "470u", col=(30, 40, 110))
    bb.silk_text(d, (FILT[0] + 26, FILT[1] - 18), "PLTR", 12)
    bb.dip(d, OPA[0], OPA[1], 8, 80, 36, ["PREAMP"], print_size=12)
    bb.silk_text(d, (OPA[0] + 48, OPA[1] - 6), "U5", 13)
    bb.dip(d, HALL[0], HALL[1], 4, 44, 24, ["HALL"], print_size=11)
    bb.silk_text(d, (HALL[0] - 76, HALL[1] - 8), "FADER", 12)
    bb.trimpot(d, WOWP[0], WOWP[1], 24, 30)
    bb.silk_text(d, (WOWP[0] - 18, WOWP[1] + 20), "WOW", 12)
    bb.body_contact(d, TOUCH[0], TOUCH[1], 11)
    bb.silk_text(d, (TOUCH[0] - 14, TOUCH[1] + 18), "TCH", 12)
    bb.resistor(d, 380, 470, 520)
    bb.silk_text(d, (482, 512), "R9", 13)
    bb.ceramic(d, HALL[0] + 50, HALL[1], 8, "104")


def on_tape(d, lyr):
    _ = lyr
    # FLIP: three taped jumpers on the direction lines (Stock, Reverse, Ping-Pong)
    for x, label, col in ((640, "STK", (30, 120, 120)), (724, "REV", (200, 100, 30)), (808, "P-P", (200, 60, 50))):
        bb.film_box(d, x, 540, 46, 24, label, col)
        bb.leads(d, (x - 12, 552), (x - 16, 564), 2)
        bb.leads(d, (x + 12, 552), (x + 16, 564), 2)


PRODUCT = "Chirpz"
TABS = ["PEDAL", "BENT"]
ACTIVE = 1
DEMO = {"Wow": (0.3, "30 %"), "Skip": (0.0, "Off"), "Drag": (0.2, "20 %"), "Grit": (0.35, "35 %"),
        "Static": (0.25, "25 %"), "Bounce": (0.0, "Off"), "Flip": (1, ""), "Bend": (1, "")}

SPEC = dict(
    mask="teal",
    title="CHIRPZ",
    rev="REV GC-76",
    mascot=("turntable", 610, 362, 0.78),
    seed=76,
    top=[
        dict(kind="knob", param="Wow", name="Wow", pad_dx=LPAD, to=(WOWP[0] - 16, WOWP[1] + 6),
             path=bb.route_hv(lpad(0), (WOWP[0] - 16, WOWP[1] + 6))),
        dict(kind="knob", param="Skip", name="Skip", pad_dx=LPAD, to=(RAM[0] - 40, RAM[1] + 26),
             path=bb.route_hv(lpad(1), (RAM[0] - 40, RAM[1] + 26))),
        dict(kind="knob", param="Drag", name="Drag", pad_dx=LPAD, to=(FILT[0] - 10, FILT[1] + 22),
             path=bb.route_hv(lpad(2), (FILT[0] - 10, FILT[1] + 22))),
        dict(kind="knob", param="Grit", name="Grit", pad_dx=LPAD, to=(RAM[0] + 40, RAM[1] + 26),
             path=bb.route_hv(lpad(3), (RAM[0] + 40, RAM[1] + 26))),
    ],
    bottom=[
        dict(kind="knob", param="Static", name="Static", pad_dx=RPAD, to=(OPA[0] + 44, OPA[1] + 10),
             path=bb.route_hv(rpad(0), (OPA[0] + 44, OPA[1] + 10))),
        dict(kind="knob", param="Bounce", name="Bounce", pad_dx=RPAD, to=(CODEC[0] + 54, CODEC[1] + 10),
             path=bb.route_hv(rpad(1), (CODEC[0] + 54, CODEC[1] + 10))),
        dict(kind="seg", param="Flip", name="Flip", options=["Stock", "Reverse", "Ping-Pong"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(DSP[0] + 72, DSP[1]), (RAM[0] - 50, RAM[1])],                                  # DSP -> SDRAM
        [(MCU[0] + 62, MCU[1] - 8), (600, MCU[1] - 8), (600, DSP[1] + 14), (DSP[0] + 72, DSP[1] + 14)],   # clock -> DSP
        [(XTAL[0] - 30, XTAL[1]), (MCU[0] + 62, MCU[1] + 8)],                            # crystal -> MCU / DSP
        [(CODEC[0] - 50, CODEC[1]), (640, CODEC[1]), (640, WOWP[1] + 20)],              # codec
        [(OPA[0] + 42, OPA[1]), (CODEC[0] - 50, CODEC[1] + 12)],                         # preamp -> codec
        [(DSP[0] - 72, DSP[1] + 8), (420, DSP[1] + 8), (420, MCU[1] - 8), (MCU[0] - 62, MCU[1] - 8)],   # chain
        [(HALL[0] + 24, HALL[1]), (OPA[0] - 42, HALL[1]), (OPA[0] - 42, OPA[1] + 12)],  # fader -> DSP side
    ],
    parts=parts,
    tape=[(724, 544, 262, 46, 0.8, 76), (FILT[0] + 10, FILT[1] + 30, 84, 24, -4.0, 18)],
    on_tape=on_tape,
    wires=[
        ((RAM[0] - 30, RAM[1] + 22), (690, 160), (770, 160), (RAM[0] + 26, RAM[1] + 22), (226, 60, 60)),   # SKIP: address lines crossed
        ((TOUCH[0] + 8, TOUCH[1] + 6), (380, 290), (480, 330), (OPA[0] - 30, OPA[1] - 10), (240, 200, 40)),  # STATIC: screw -> preamp
        ((XTAL[0] + 20, XTAL[1] + 14), (700, 250), (690, 270), (CODEC[0] - 30, CODEC[1] - 20), (236, 236, 236)),   # WOW
    ],
    leads=[],
    glue=[(WOWP[0], WOWP[1] + 2, 30, 24), (TOUCH[0], TOUCH[1], 24, 20)],
    kapton=[(RAM[0] + 30, RAM[1] + 34, 56, 14, 6, 21)],
    notes=[
        (640, 40, "address lines crossed", 19, -2),
        (780, 196, "clock wobbles", 19, 3),
        (334, 256, "touch the preamp", 19, 3),
        (330, 380, "big platter cap", 19, -3),
        (488, 466, "debounce pulled", 19, -2),
        (800, 140, "low bits lifted", 19, 2),
        (616, 500, "direction jumpers", 19, -3, bb.PAINT_RED),
        (866, 566, "flip it", 20, -5),
    ],
    arrows=[[(904, 578), (926, 568), (950, 556)]],
    skulls=[(1150, 120, 10)],
    stars=[(372, 52), (944, 440)],
    tag=(856, 330),
    legend=(360, 570),
)
