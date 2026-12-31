# Chirpz

Chirpz is a scratch insert effect for standalone Akai MPCs. Put it on any track and it keeps listening: at the end of
every few bars (FILL), or whenever you stomp SCRATCH, it grabs the last beat of that track, drops it on a virtual
record and scratches it in time with the MPC: babies, chirps, tears, transformers, flares, orbits, crabs, twiddles,
scribbles, drags, releases, hydroplanes and a mixed routine. The record has weight (it is pushed by a hand and pulled
back to speed by the platter under a slipmat), the crossfader cuts with no clicks, and the beat ducks under the
scratch. No MIDI needed: effects on the MPC get no MIDI, so the pattern is picked with a knob or a Q-Link.

![Chirpz, PEDAL page](docs/skin-preview/Chirpz%20-%20PEDAL%20(clean).png)

The first screen is the pedal, a 3D box on the left (eight knobs in three strips, RECORD, HAND and MIXER, the HOLD
toggle and the SCRATCH and BYPASS footswitches, all live) and a control deck on the right that carries the Q-Link
columns. Press PEDAL again for MORE: the rest of the deck (SNAP, PITCH, SPEED, FEEL), the fader (CURVE, HAMSTER, TONE, END) and the timing
(QUANTIZE, SWING, WIDTH, LEVEL). The BENT page holds seven circuit bends.

**Status:** 0.2.0 (2026-12-14): built and tested offline (DSP tests pass, the native build passes host_sim,
the skin checks clean) and tried on an MPC Key 61 (firmware 3.10.1.12). First public release.

## Requirements

* An MPC with MPC OS 3.10.1 or later.
* On the MPC, set **Preferences > Enhancements (Beta) > Enable Enhancements** and **External Plugin Support**.

## Install

1. Copy the folder `GreasyCratez - VST - Chirpz` into the folder `VST2 Plugins` at the root of an MPC drive.
2. Restart the MPC.
3. Add Chirpz as an insert effect on a track or program: **External VST Plugins > GreasyCratez > Chirpz**.
4. Press play. With the defaults Chirpz chirps the last two beats of every fourth bar.

To remove Chirpz, delete the folder.

## MPC Sample (Knob FX)

Chirpz also runs on the MPC Sample as a Knob FX. You need firmware 1.4.0 or later. Set **MIDI Config > Dev
Enhancements (Beta) > Custom Plug-In Support**. Install Chirpz through the microSD card in SD Card Access mode. The
MPC Sample shows no plugin pages. The other controls keep the values of the loaded program.

| Knob | Without Shift | With Shift |
|---|---|---|
| 1 | Pattern | Cue |
| 2 | Reach | Fill |
| 3 | Beat | Deck |

## The controls

| Control | What it does |
|---|---|
| GRAB | How much of the track goes on the record: 1/8, a beat (default), half a bar or a bar, always the last one before the scratch starts. |
| CUE | Where the needle drops in the grab: 0 % at its start, 100 % at its end (held back far enough that the hand always has room to reach: the longer REACH, the less of the end of the grab the needle can use). |
| HOLD | LIVE: every scratch grabs fresh audio. KEEP: the record stays on the deck, so every scratch cuts the same sound. |
| PATTERN | The scratch: Baby, Forward, Backward, Chirp, Tear, Transformer, 1-Click Flare, 2-Click Flare, Orbit, Crab, Twiddle, Scribble, Drag, Release, Hydroplane, Routine. |
| REACH | How far the hand moves the record each stroke: 25 ms of audio (a nudge) to 600 ms (a long pull). Default 185 ms. |
| RATE | Half, Normal or Double: the pattern at half or twice its speed. |
| FILL | When the scratch comes in by itself: Off, or the last beat, two beats or bar of every 1, 2, 4 or 8 bars. |
| BEAT | The track under the scratch while it plays: off at the left, unity at 100. Default -3.9 dB. |
| DECK | The scratch's level, unity at 100. |
| SCRATCH | A latching footswitch: the hand starts at the next QUANTIZE step and keeps scratching until you stomp again. |
| BYPASS | On / off. Bypass is clean: the input passes untouched. |
| SNAP | The needle finds the hit: it moves to just before the first transient within 80 ms after CUE. On by default. |
| PITCH | The pitch fader, -8 % to +8 %. |
| SPEED | 33, 45 or 78: the platter's speed, which sets how fast a release runs. |
| FEEL | A human hand: strokes come a touch late and land a little short or long. Robot at the left. |
| CURVE | The crossfader's cut: Hard (0.6 ms), Medium (2 ms) or Soft (7 ms). Every cut is a smooth ramp, so none clicks. |
| HAMSTER | The fader turned round: open where it was shut, shut where it was open. |
| TONE | The scratch's EQ only: darker to the left, thinner to the right, flat at noon. |
| END | How a fill finishes: Cut (the fader shuts), Ride (the record is let go and rides into the downbeat) or Spin (a backspin). |
| QUANTIZE | Where SCRATCH comes in: the next 1/16, 1/8, beat or bar. |
| SWING | The hand's swing, 50 % (straight) to 75 %. |
| WIDTH | The scratch's stereo: Mono to 100 %. |
| LEVEL | Output level, 100 = unity. |

Chirpz follows the MPC's song position while it plays, so its fills land on the bar. With the MPC stopped it runs on
its own clock at the MPC's tempo, so SCRATCH still works.

25 programs: Init, then Boom Bap Chirps, Baby Steps, Transformer Funk, Flare Session, Orbit Lab, Crab Walk, Tear It
Up, Scribble Hats, Lazy Drag, Backspin Outro, Hydroplane Glide, Battle Routine, Cut The Beat, Hamster Chirps,
Twiddle Tricks, Double Time Babies, Always Scratching, 45 Release Ride and Swing Chirps, and five Bent programs
(Warped Wax, Skipping Needle, Bouncy Fader, Gritty Reverse, Dusty Drag). Every program is level-matched to the dry
track (-2.8 to +1.4 dB). Picking a program moves the knobs on the screen to its values.

## Pages and Q-Links

Touch a control to put its Q-Link bank on the four Q-Link knobs. Each bank is one column of the screen, top to bottom.

| Page | Banks (each bank one column, top to bottom) |
|---|---|
| PEDAL | Grab, Cue, Hold · Pattern, Reach, Rate · Fill, Beat, Deck · Scratch, Engage |
| MORE (press PEDAL again) | Snap, Pitch, Speed, Feel · Curve, Hamster, Tone, End · Quantize, Swing, Width, Level |
| BENT | Wow, Skip, Drag, Grit · Static, Bounce, Flip, Bend |

In Program mode the Q-Links hold Pattern, Reach, Rate, Grab · Cue, Fill, Beat, Deck · Speed, Pitch, Curve, End ·
Scratch, Engage, Hold, Level.

## What works, what does not

* Works (tested on the computer, `tests/dsp_test.cpp`, at 90 and 120 bpm): every pattern makes the number of sounds a
  bar its description gives (a baby 16 at Normal, 8 at Half, 32 at Double; a chirp 16; a tear 12; a crab 32; a
  scribble 56), on the 1/16 grid; the track is untouched outside the fill windows; SCRATCH starts on the next beat;
  the platter plays the record at x1, x1.08 and x0.92 with PITCH and at 45 / 33 within 2 %; the fader's cuts stay
  28 dB under a hard switch above 8 kHz; bypass bit-exact, BENT off bit-identical; 25 s of random settings, tempos
  and loop jumps with no NaN; odd block sizes and 48 / 96 kHz run. host_sim PASS.
* The scratch timings come from studies of real DJs where they exist (`docs/DESIGN.md`); where none gives a figure
  (how fast the slipmat drags the record back to speed, the scribble's rate) the figure is ours.
* Turning FLIP or BEND while a scratch plays can click once. Set them between fills.
* A scratch is only as good as the grab: a beat with a clear hit (a vocal, a horn, a snare) scratches best.

## CPU

About 0.3 % of one PC core scratching all the time with every bend up (360 x real time); host_sim measures 0.14 % of
a block on average. Not measured on the MPC yet.

## BENT

The pedal's DSP board after a circuit bender got to it (REV GC-76). Bend down = the stock pedal, bit for bit.

| Bend | What it does |
|---|---|
| Wow | The clock wobbles: the record's pitch wows, up to 12 %. |
| Skip | The needle skips grooves (mostly back, a stuck groove) while the record moves. |
| Drag | The platter is sluggish: strokes lag behind the hand and a release takes up to five times longer. |
| Grit | The record loses bits and rate: down to about 6 bits and a sixth of the rate. |
| Static | Crackle on the record that follows its speed. |
| Bounce | The fader's contacts chatter at every cut. |
| Flip | Stock, Reverse (the hand's travel read backwards) or Ping-Pong (each stroke thrown to the other side). |

## Look

Our own design, not a copy of any product: a petrol-teal enamel box with an orange pinstripe, tall black knobs (orange
caps on the HAND strip), and a record half sunk into the face with the Greasy.wtf mark on its label. The dot of the i in
"chirpz" is a small record. The box is a path-traced 3D model (the route of Junkz and Howlz); the deck beside it is a
black felt slipmat. Details in `docs/DESIGN.md`.

## Contact

Found a bug? Open an issue here with the plugin version, your MPC model and MPC OS version.
Anything else: [support@greasy.wtf](mailto:support@greasy.wtf). New releases and announcements:
[Discord](https://greasy.wtf/discord). Made something with it? We love being tagged:
[X @GreasyCratez](https://x.com/GreasyCratez) · [Instagram @greasy.wtf](https://instagram.com/greasy.wtf),
or post it in #show-and-tell on [Discord](https://greasy.wtf/discord).
All GreasyCratez plugins: [greasy.wtf/cratez](https://greasy.wtf/cratez) and [mpcplug.com](https://mpcplug.com).
The plugins are free. [Leave a tip](https://ko-fi.com/greazy).

## Licence

MIT, Copyright (c) 2026 GreasyCratez. Fonts: OFL (`tools/fonts/`). All DSP is original.

## Changes

* **0.2.0** (2026-12-14): a new 3D pedal skin (the route of Junkz and Howlz) and a sound quality check with four fixes:
  REACH and SWING glide over about 30 ms when turned during a scratch (they used to jump the record, a zipper noise);
  a scratch that began before anything was recorded (SCRATCH already on when the plugin loads) now starts as soon as there
  is something to scratch (it stayed silent for good, with the beat still ducked); CUE near the end of a grab no longer runs
  the hand into the end of the record (a click, then flat strokes); BENT SKIP stays near the grabbed beat instead of
  drifting back until the record is pinned. Parameters, their order and the Q-Links are unchanged.
* **0.1.0** (2026-12-14): first build (internal test build, never released).
