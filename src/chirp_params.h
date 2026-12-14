// chirp_params.h - Chirpz parameter list.
//
// SPDX-License-Identifier: MIT
//
// PARAMETER ORDER IS FROZEN once released (saved projects, the skin, the Q-Links and the MPC Sample Knob FX mapping
// depend on it). Only ever append.
//
// Chirpz is a scratch pedal of our own design, not a copy of any product: a RECORD strip (what goes on the deck), a
// HAND strip (how the record is moved) and a MIXER strip (when the scratch comes in and how loud), two footswitches
// (SCRATCH latches the hand on, BYPASS), a MORE panel and the BENT page. Knobs run 0..127; choices are their index.

#pragma once

namespace chp {

enum P
{
    // --- param 0: LEVEL (the host nudges parameter 0 on every load: an output level is harmless) ---------------
    kLevel,
    // --- the face, strip by strip ----------------------------------------------------------------------------------
    kGrab, kCue, kHold,                        // RECORD: how much of the track goes on the deck, where the needle sits, keep it
    kPattern, kReach, kRate,                   // HAND: the scratch, how far the hand moves the record, how fast the pattern runs
    kFill, kBeat, kDeck,                       // MIXER: when the scratch comes in, the beat under it, the scratch's level
    kScratch, kEngage,                         // footswitches: SCRATCH (latching, the hand stays on), BYPASS
    // --- MORE: the rest of the deck, the fader and the clock --------------------------------------------------------
    kSnap, kPitch, kSpeed, kFeel,              // find the hit at the cue; pitch fader; 33 / 45 / 78; human timing
    kCurve, kHamster, kTone, kEnd,             // fader curve; fader reversed; scratch EQ; how a fill ends
    kQuantize, kSwing, kWidth,                 // when the SCRATCH footswitch starts; swing of the hand; scratch width
    // --- BENT page: bends on the pedal's board, all inert while Bend is down ------------------------------------
    kBWow, kBSkip, kBDrag, kBGrit, kBStatic, kBBounce, kBFlip, kBend,
    kNumParams
};

}  // namespace chp
