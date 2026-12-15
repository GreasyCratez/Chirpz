# Chirpz: design notes

A scratch insert effect: it keeps a record of the track it sits on, and a hand scratches that record in time with
the MPC, through a crossfader, over the track. Asked for by the user on 2026-12-14 ("suggest some effect that is not
currently listed on OpenMPC or SampleMod that is popular and unique ... then build it, follow our handbook"); offered
with Strumz the same night and both picked ("Those are great build them out"). Name **Chirpz** proposed by Claude,
**not yet confirmed by the user**. uid `Chpz`, BENT REV **GC-76** (teal mask, a turntable in the copper). Built on the
Sitarz 0.1.0 shell (no threads, no host calls, deferred prepare / reset on the audio thread).

## Why this effect

The idea search on 2026-12-14 found no scratch effect on OpenMPC, SampleMods, the Z-Series pack or the GreasyCratez
catalog. Scratching is the sound most tied to hip-hop production, and MPC owners have long asked how to scratch in
standalone: the MPC has no turntable input and no scratch tool, and effects get no MIDI, so a "scratch" today means
chopping and pitching samples by hand. Chirpz does it as an insert: any track, in time, hands free.

## Sources

- **Kjetil Falkenberg Hansen, "The basics of scratching", Journal of New Music Research 31:4 (2002)**,
  [Hansen02_JNMR.pdf](https://www.speech.kth.se/~hansen/files/thesis/Hansen02_JNMR.pdf). Measured DJ performances:
  a baby scratch is about two 1/16 notes at about 75 bpm (about 0.4 s a back-and-forth); the hand's travel runs from
  under 10 to over 90 degrees each way; a chirp closes the fader soon after the push starts and opens it only for the
  end of the pull; a 2-click flare makes three sounds a stroke, a 2-click orbit six; a tear splits a stroke (usually
  the pull) with a halt; a transformer clicks the fader on and off during long slow strokes; a hydroplane is a
  released record with the hand rubbing it "about 30 slowdowns a second"; twiddle and crab bounce the fader between
  the thumb and two (twiddle) or three to four (crab) fingers in one stroke; "both hydroplane- and scribble-scratches
  produce continuous breaks in the sound". A turntable's pitch control is +-8 %. The platter takes about 0.7 s
  (a third of a turn) from standstill to full speed: that is the motor starting.
- **DJ Wiki, "Scratching"**, [dj.fandom.com](https://dj.fandom.com/wiki/Scratching?oldid=3072): names and shapes of
  the chirp, tear, transformer (the fader is never open at a change of direction), flare (the direction changes on an
  open fader), orbit, twiddle (2 clicks), crab (3 to 4 clicks), drag (slow) and release.
- Everything else is ours, listed below. All DSP is original.

## Our figures (no source gives them)

| What | Ours | Why |
|---|---|---|
| A released record back to speed | 0.12 s (BENT DRAG: up to 0.6 s) | The 0.7 s Hansen measures is the motor starting from rest. A release lets go of a record whose platter is already turning under the slipmat; the mat's friction drags it up far faster. 0.12 s sounds right against recordings of releases and keeps a release inside a 1/16 at 90 bpm. |
| Scribble rate | 8 back-and-forths a beat (12 a second at 90 bpm), strokes of 3/48 of a beat, 12 % of REACH | Hansen describes the scribble as a tensed-arm spasm and gives no rate. |
| A record at rest makes no sound | the output fades in over the first 0.35 x of normal speed (smoothstep, smoothed over 1 ms) | A phono cartridge reads groove velocity, so a stopped record is silent and a slow one is quiet. This is also what makes each turn of a baby scratch a gap, as on a real deck. |
| The crossfader's cut | a smoothstep ramp of 0.6 / 2 / 7 ms (CURVE Hard / Medium / Soft) | Hansen describes fader clicks only in words. 0.6 ms is as sharp as a cut gets without an audible click. |
| FEEL | up to 15 % of a stroke late, travel +-18 %, a +-3 % offset | A loose human hand; 16 (default) is a slight one. |
| REACH | 25 ms to 600 ms of audio, exponential, default 185 ms | Hansen's 10 to 90 degrees at 33 rpm is about 50 ms to 450 ms of a record's audio. |
| BEAT | the track ducks by BEAT only while the scratch plays (default -3.9 dB) | A DJ pulls the beat down under a scratch; full mute is BEAT 0. |

## How it works

**The record.** The input is written all the time into a stereo ring (about 12 s at 44.1 kHz) with three half-band
decimated copies (1/2, 1/4 and 1/8 rate, a 39-tap Kaiser half-band each). When a scratch starts, the last GRAB of
audio, measured on the MPC's beat grid, goes on the deck; CUE sets where the needle drops in it, and SNAP moves it to
just before the first hit within 80 ms after the cue. The ring keeps recording underneath (so the next grab has no
splice in it) and stops only if a scratch runs so long that it would record over the record in use. HOLD stops it.
Reads use 4-point Hermite interpolation and pick the copy that suits the record's speed (blended between copies over
about 1 ms), so a fast flick does not alias the way plain resampling does.

**The hand.** `src/chirp_patterns.h` holds the 16 patterns on a grid of 48 units a quarter note, as two tracks: the
hand's strokes and the fader's open / close events. A stroke is a half-cosine from wherever the record is to its
target (so the record stops at each turn). A release lets go: the platter drags the record up to speed (above). The
clock is the MPC's song position while it plays, else a free clock at the MPC's tempo. RATE halves or doubles the
pattern; SWING delays the off-beat 1/16s.

**The fader.** Every open and close is a ramp (CURVE), so no cut clicks. HAMSTER reverses it.

**When.** FILL plays the pattern in the last beat(s) or bar of every N bars; SCRATCH starts it at the next QUANTIZE
step and keeps it on. END shapes the end of a fill: Cut (the fader shuts on the bar line), Ride (the record is let go
and plays into the downbeat) or Spin (a backspin: the hand throws the record backwards at four times its speed and
the platter brings it back, smoothed over 6 ms so the throw itself never clicks).

**The mixer.** The track passes untouched outside a scratch. During one, the track is at BEAT and the scratch, after
TONE (a one-pole tilt: low-pass 18 kHz down to 1.5 kHz to the left, high-pass 20 Hz up to 600 Hz to the right) and
WIDTH, at DECK. LEVEL sets the output. BYPASS is an exact copy of the input, with a short crossfade when it switches.

**The patterns, and what the tests count** (sounds a bar, at REACH 80 and RATE Normal, 1 kHz tone through the full
chain, onsets counted after a 300 Hz high-pass):

| Pattern | Shape | Sounds a bar |
|---|---|---|
| Baby | push and pull, fader open | 16 |
| Forward / Backward | the push / the pull heard | 8 / 8 |
| Chirp | a fast baby, fader shut just after each push starts | 16 |
| Tear | a push, then the pull split by a halt | 12 |
| Transformer | long strokes, fader clicked in 1/32s, never open at a turn | 24 to 28 |
| 1-Click / 2-Click Flare | the fader closes once / twice mid-stroke | 24 / 16 |
| Orbit | a 2-click flare both ways | 24 |
| Crab | the fader tapped open 4 times a stroke | 32 |
| Twiddle | 2 taps a stroke | 32 |
| Scribble | tiny fast strokes, drifting forward | 56 (test range 40 to 64) |
| Drag | a slow push and pull | 4 |
| Release | let go, caught, pulled back shut | 4 |
| Hydroplane | a release rubbed by the hand | 4 to 8 |
| Routine | two bars of baby, chirp, transformer, flare, crab, tear and release | 20 (test range 14 to 40) |

## Tests (`tests/dsp_test.cpp`, all pass 2026-12-14)

Bypass exact; Bend off bit-identical; every pattern well formed (records come back, flares and orbits close, crab 4 and
twiddle 2 opens a stroke, the transformer never open at a turn); the sound counts above at 90 and 120 bpm, on the 1/16
grid, the track untouched outside the fill; RATE Half 8 and Double 32 babies; fill windows for seven FILL settings;
SCRATCH quantized to the beat; the free clock with the MPC stopped; HOLD (2 % tolerance) and SNAP; the platter plays
a 500 Hz tone at x1, x1.08, x0.92 and x1.35 (PITCH, SPEED 45) within 2 %; clicks: the worst burst above 8 kHz across
every pattern, curve and end is -28.6 dB against a hard switch's -3.4 dB; odd block sizes in place match; 48 and 96
kHz run; defaults and all 25 programs at 90 and 120 bpm level-matched (-2.8 to +1.4 dB against bypass, peak 0.60 on a
0.60 loop); 25 s of random settings, tempos and loop jumps finite; CPU 0.28 % of one core (360 x real time).

## Look

**0.2.0 (2026-12-14), the 3D pedal.** Asked for by the user ("redo the UI ... copy the formula used to create Junkz
and recently the Howlz"): the route of handbook `references/pedal-3d-process.md`. A petrol-teal enamel box
(34, 98, 104) under a cream and orange screen print, painted from code (`tools/face_paint.py`, 5 px a face unit, fixed
seeds), modelled and path-traced in Blender (`tools/render_pedal.py`, positions in `tools/face_geom.py`), the plate and
`anchors.json` checked in under `tools/chassis/`. Three strips, one per Q-Link column: RECORD (GRAB, CUE, HOLD), HAND
in orange (PATTERN, REACH, RATE, orange caps on the knobs), MIXER (FILL, BEAT, DECK). The tall scalloped knob is
Junkz's. A record is sunk into the lower face (black grooves, the gaps between tracks, an orange label with the
Greasy.wtf mark), "chirpz" in a heavy lowercase on it, the i's dot a small record; a footswitch either side of the
label with a lamp above it. Live on the plate: eight pointer film strips, the HOLD toggle (two rendered positions), the
two lamps, the two footswitches. The control deck is a black felt slipmat with the same Q-Link columns (PEDAL: four,
the fourth the footswitches; MORE: three and a record-sleeve card). Q-Links.json is byte-identical to 0.1.0. The BENT
page is the family's board (teal mask, a turntable in the copper, REV GC-76). Fonts: Archivo Black, Barlow Semi
Condensed, Montserrat (all OFL).

0.1.0 was a flat satin graphite face (git history, branch test/0.1.0).

## Quality check, 2026-12-14

Rendered with the engine headers in a harness outside the project (a synthetic kick, snare, hat, bass, pad, sweep and
"ahh" loop and pure tones; fuzz over 3 sample rates, 3 block sizes and tempos 20 to 400). Four defects, all fixed in 0.2.0
and each pinned by a test in `tests/dsp_test.cpp` section 9b that fails without its fix:

1. **REACH and SWING zipper.** Both were read once per block, so a knob turned during a scratch jumped the record at every
   block (REACH +10 / s: high-frequency burst at -16 dB, a still knob -86 dB). Now smoothed with a 30 ms one-pole per
   sample (`rsCur_`, `swingCur_`); with the knobs still the output is bit-identical.
2. **A scratch begun on an empty record stayed dead.** With SCRATCH already on at a load, the session started with under
   50 ms recorded, was marked empty and never looked again, but the beat still ducked. It now ends and restarts (same place
   in the pattern) once 0.1 s is recorded. This also hid in the tests: the factory program "Always Scratching" measured
   exactly the BEAT duck (-2.8 dB) with no scratch at all.
3. **The hand ran off the end of the record.** CUE 110 to 127 with a Beat grab and a long REACH flattened the strokes against
   the end (a click, then a quiet scratch). The needle now drops no later than the end of the grab less 1.3 x REACH.
4. **BENT SKIP drifted.** The needle jumped mostly backwards and never came back, so after 15 to 20 s it was pinned at the
   start of the record (a constant offset and a pulse). A jump that would take it more than 0.12 s from the grabbed beat, or
   out of the record, goes the other way.

Measured and left as it is (taste or physics, noted so nobody re-derives it): the scratch and the dry beat add, so a hot
(0.95 peak) kick train with BEAT 80 to 100 can reach +1.7 to +5 dBFS (a source at 0.6 stays under 0.75); the gaps between
baby strokes shrink with tempo (15 ms at 60 bpm, 2 ms at 120, none at 180, so REACH wants to come down as the tempo goes
up); the transformer's first and last gates are 9 to 17 dB quieter at REACH 80 (strokes run under the 0.35 x silence ramp;
the programs use REACH 96 to 100); PITCH and SPEED only change the release, hydroplane and the Ride / Spin ends (a PITCH
knob does nothing on a chirp, as on a real deck); the resampler (Hermite on three decimated copies) leaves images 14 to 30
dB under a pure tone above 8 kHz at non-integer speeds and droops 4 dB at 15.5 kHz at unity, inaudible on real material;
a WIDTH or TONE jump in one block gives a -40 dB burst; with BEAT 0 to 50 the dry leaves in 6 ms while the record is still
at rest, a 10 to 15 ms dropout at the start of a fill. Clean: output equals input outside fills, no NaN or denormals in the
fuzz, cuts and fill starts and Cut ends -62 to -86 dB above 8 kHz, Ride / Spin ends -35 to -43 dB, SCRATCH switched off
mid-stroke -57 dB, a playhead jump mid-fill -41 to -57 dB, stereo and HOLD and SNAP as designed, all seven bends.

## Known limits

* Turning FLIP or BEND while a scratch plays can click once (the read position jumps).
* The grab is only as good as the track: a clear hit scratches best; a pad or a held chord scratches softly.
* Not measured on an MPC yet (CPU, the look of the pages, the feel of the Q-Links).
