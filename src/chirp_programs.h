// chirp_programs.h - Chirpz parameter defaults and factory programs, and how a full set of parameter values becomes
// engine settings. Shared by the plugin (src/Chirpz.cpp) and the tests, so the tests render the programs that ship.
//
// SPDX-License-Identifier: MIT

#pragma once

#include "chirp_engine.h"
#include "chirp_params.h"

#include <algorithm>
#include <cmath>
#include <vector>

namespace chp {

// Pattern index: 0 Baby, 1 Forward, 2 Backward, 3 Chirp, 4 Tear, 5 Transformer, 6 1-Click Flare, 7 2-Click Flare,
// 8 Orbit, 9 Crab, 10 Twiddle, 11 Scribble, 12 Drag, 13 Release, 14 Hydroplane, 15 Routine.
// Fill: 0 Off, 1 Beat / 4 Bars, 2 2 Beats / 4 Bars, 3 Bar / 4 Bars, 4 Beat / 2 Bars, 5 2 Beats / 2 Bars, 6 Bar / 2 Bars,
// 7 Beat / Bar, 8 2 Beats / Bar, 9 Bar / 8 Bars. Grab: 0 1/8, 1 Beat, 2 Half Bar, 3 Bar. End: 0 Cut, 1 Ride, 2 Spin.

// Every parameter's default, on its plain scale (knobs 0..127; choices as their index; toggles 0 / 1).
inline float defaultValue(int i)
{
    switch (i)
    {
        case kLevel: return 100.0f;
        case kGrab: return 1.0f;          // the last beat
        case kPattern: return 3.0f;       // Chirp
        case kReach: return 80.0f;        // 185 ms of the record
        case kRate: return 1.0f;          // Normal
        case kFill: return 2.0f;          // the last 2 beats of every 4 bars
        case kBeat: return 80.0f;         // the beat 3.9 dB down under the scratch
        case kDeck: return 100.0f;
        case kEngage: return 1.0f;
        case kSnap: return 1.0f;
        case kPitch: return 64.0f;        // 0 %
        case kFeel: return 16.0f;
        case kCurve: return 1.0f;         // Medium (2 ms)
        case kTone: return 64.0f;         // flat
        case kQuantize: return 2.0f;      // Beat
        case kWidth: return 127.0f;
        default: return 0.0f;
    }
}

struct KV { int p; float v; };
struct ProgDef { const char* name; std::vector<KV> kv; };

// Program 0 is a working, engaged scratch (Knob FX: Pattern, Reach, Beat; shifted Cue, Fill, Deck).
inline const std::vector<ProgDef>& programs()
{
    static const std::vector<ProgDef> list = {
        { "Init", {} },
        { "Boom Bap Chirps", { { kPattern, 3 }, { kFill, 4 }, { kBeat, 90 }, { kReach, 76 } } },
        { "Baby Steps", { { kPattern, 0 }, { kFill, 7 }, { kReach, 70 }, { kBeat, 90 } } },
        { "Transformer Funk", { { kPattern, 5 }, { kFill, 3 }, { kBeat, 70 }, { kReach, 96 } } },
        { "Flare Session", { { kPattern, 7 }, { kFill, 5 }, { kReach, 84 } } },
        { "Orbit Lab", { { kPattern, 8 }, { kFill, 8 }, { kBeat, 76 } } },
        { "Crab Walk", { { kPattern, 9 }, { kFill, 2 }, { kReach, 88 }, { kCurve, 0 } } },
        { "Tear It Up", { { kPattern, 4 }, { kFill, 4 }, { kReach, 90 } } },
        { "Scribble Hats", { { kPattern, 11 }, { kGrab, 0 }, { kReach, 70 }, { kFill, 7 }, { kTone, 80 } } },
        { "Lazy Drag", { { kPattern, 12 }, { kRate, 0 }, { kFill, 3 }, { kBeat, 100 }, { kReach, 100 } } },
        { "Backspin Outro", { { kPattern, 13 }, { kEnd, 2 }, { kFill, 9 }, { kBeat, 60 } } },
        { "Hydroplane Glide", { { kPattern, 14 }, { kFill, 4 } } },
        { "Battle Routine", { { kPattern, 15 }, { kFill, 6 }, { kBeat, 50 }, { kReach, 84 } } },
        { "Cut The Beat", { { kPattern, 1 }, { kBeat, 0 }, { kFill, 5 } } },
        { "Hamster Chirps", { { kPattern, 3 }, { kHamster, 1 }, { kFill, 4 } } },
        { "Twiddle Tricks", { { kPattern, 10 }, { kFill, 2 }, { kCurve, 0 } } },
        { "Double Time Babies", { { kPattern, 0 }, { kRate, 2 }, { kFill, 4 }, { kReach, 60 } } },
        { "Always Scratching", { { kPattern, 15 }, { kScratch, 1 }, { kFill, 0 }, { kBeat, 85 } } },
        { "45 Release Ride", { { kPattern, 13 }, { kSpeed, 1 }, { kEnd, 1 }, { kFill, 3 } } },
        { "Swing Chirps", { { kPattern, 3 }, { kSwing, 80 }, { kFeel, 40 }, { kFill, 4 } } },
        // the BENT page
        { "Bent: Warped Wax", { { kBend, 1 }, { kBWow, 80 }, { kPattern, 12 }, { kFill, 3 } } },
        { "Bent: Skipping Needle", { { kBend, 1 }, { kBSkip, 70 }, { kPattern, 0 }, { kFill, 2 } } },
        { "Bent: Bouncy Fader", { { kBend, 1 }, { kBBounce, 90 }, { kPattern, 9 }, { kFill, 4 } } },
        { "Bent: Gritty Reverse", { { kBend, 1 }, { kBGrit, 80 }, { kBFlip, 1 }, { kPattern, 3 }, { kFill, 4 } } },
        { "Bent: Dusty Drag", { { kBend, 1 }, { kBStatic, 70 }, { kBDrag, 60 }, { kPattern, 0 }, { kFill, 2 } } },
    };
    return list;
}

// A program's full set of plain values.
inline std::vector<float> programValues(const ProgDef& p)
{
    std::vector<float> v((size_t)kNumParams);
    for (int i = 0; i < kNumParams; ++i) v[(size_t)i] = defaultValue(i);
    for (const KV& x : p.kv) v[(size_t)x.p] = x.v;
    return v;
}

// Plain parameter values -> engine settings (what the plugin does every block).
inline chz::Settings toSettings(const float* v)
{
    auto I = [&](int i) { return (int)std::lround(v[i]); };
    auto B = [&](int i) { return v[i] >= 0.5f; };
    chz::Settings s;
    s.engage = B(kEngage);
    s.level = v[kLevel];
    s.grab = std::clamp(I(kGrab), 0, chz::kNumGrabs - 1);
    s.cue = v[kCue];
    s.hold = B(kHold);
    s.pattern = std::clamp(I(kPattern), 0, chz::kNumPatterns - 1);
    s.reach = v[kReach];
    s.rate = std::clamp(I(kRate), 0, 2);
    s.fill = std::clamp(I(kFill), 0, chz::kNumFills - 1);
    s.beat = v[kBeat];
    s.deck = v[kDeck];
    s.scratch = B(kScratch);
    s.snap = B(kSnap);
    s.pitch = v[kPitch];
    s.speed = std::clamp(I(kSpeed), 0, 2);
    s.feel = v[kFeel];
    s.curve = std::clamp(I(kCurve), 0, 2);
    s.hamster = B(kHamster);
    s.tone = v[kTone];
    s.end = std::clamp(I(kEnd), 0, 2);
    s.quantize = std::clamp(I(kQuantize), 0, 3);
    s.swing = v[kSwing];
    s.width = v[kWidth];
    s.bend = B(kBend);
    s.bWow = v[kBWow]; s.bSkip = v[kBSkip]; s.bDrag = v[kBDrag]; s.bGrit = v[kBGrit];
    s.bStatic = v[kBStatic]; s.bBounce = v[kBBounce];
    s.bFlip = std::clamp(I(kBFlip), 0, 2);
    return s;
}

}  // namespace chp
