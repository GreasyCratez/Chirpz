"""Chirpz face geometry, shared by the painter (face_paint.py) and the 3D bake (render_pedal.py). No dependencies.

Face units: 360 wide x 620 tall, origin top left. Our own layout (there is no product to copy): three strips of
controls (RECORD, HAND, MIXER), a record sunk into the lower face with the wordmark on its grooves, a footswitch
either side of the record's label.
Model space (Blender): inches, x to the right, y to the back (top of the pedal), z up, origin under the box's centre.
"""
FW, FH = 360, 620
PED_W = 2.90                         # inches across
PED_L = PED_W * FH / FW              # 4.99 long
PED_H = 1.40                         # box height
UNIT = PED_W / FW                    # inches per face unit

COLS = (70, 180, 290)
ROWS = (124, 220, 316)
KNOB_R = 28                          # face units (the cap's widest radius)
# name -> (u, v), by strip (column): RECORD, HAND, MIXER
KNOBS = {"Grab": (COLS[0], ROWS[0]), "Cue": (COLS[0], ROWS[1]),
         "Pattern": (COLS[1], ROWS[0]), "Reach": (COLS[1], ROWS[1]), "Rate": (COLS[1], ROWS[2]),
         "Fill": (COLS[2], ROWS[0]), "Beat": (COLS[2], ROWS[1]), "Deck": (COLS[2], ROWS[2])}
HAND = ("Pattern", "Reach", "Rate")  # the orange-capped knobs
TOGGLE = (COLS[0], ROWS[2])          # HOLD: up = KEEP, down = LIVE
FS = {"Scratch": (66, 556), "Engage": (294, 556)}          # footswitches
LEDS = {"Scratch": (66, 506), "Engage": (294, 506)}        # their lamps
LED_R = 6.6
REC_C, REC_R = (180, 596), 214       # the record: centre (below the face's lower edge), radius
LABEL_R = 66                         # the record's label
WORD_BASE, WORD_XH = 446, 36         # wordmark baseline and x-height
JACK_V = 340                         # the side jacks, face units from the top


def model_xy(u, v):
    """Face units -> model x, y."""
    return (u - FW / 2.0) * UNIT, (FH / 2.0 - v) * UNIT
