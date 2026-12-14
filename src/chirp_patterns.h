// chirp_patterns.h - the hand: sixteen scratch patterns, written as a DJ performs them.
//
// SPDX-License-Identifier: MIT
//
// A pattern is two tracks against a clock of 48 units per quarter note (a 1/16 is 12 units, a 1/32 is 6, a triplet
// 1/8 is 16):
//   * the HAND: segments that move the record. A position is a share of REACH (0 = the needle at the cue, 1 = the
//     hand's full travel). Hand strokes follow a half-cosine (the hand speeds up and slows down, so the record stops
//     at each turn, as a real baby scratch does); Hold keeps the record still; Release lets go and the motor pulls the
//     record up to speed; Hydro is a forward release with the hand rubbing the record about 30 times a second.
//   * the FADER: open / close events (the crossfader cut), in the same units.
// Every stroke starts from wherever the record really is, so a pattern after a release or a human slip still lands.
//
// The shapes follow how the scratches are taught and measured (sources in docs/DESIGN.md):
//   Baby        the record pushed and pulled, fader open (about two 1/16s per stroke pair at 75-90 bpm)
//   Forward     the push heard, the fader closed on the way back (a cut / stab)
//   Backward    the pull heard, the push hidden
//   Chirp       a fast baby where the fader closes just after the push starts and opens only for the end of the pull
//   Tear        one push, then the pull split in two by a brief halt, fader open
//   Transformer long slow strokes with the fader clicked on and off in 1/32s, never open at a turn
//   1-Click / 2-Click Flare   the fader starts open and closes 1 or 2 times mid-push (2 clicks = 3 sounds)
//   Orbit       a 2-click flare both ways (6 sounds a cycle)
//   Crab        the fader closed, tapped open 4 times per stroke by the fingers
//   Twiddle     2 taps per stroke (thumb and two fingers)
//   Scribble    a tensed arm: tiny strokes, 8 back-and-forths a beat (12 a second at 90 bpm), drifting forward
//   Drag        a very slow push and pull: low and slurred
//   Release     the record let go, the motor brings it up to speed, then it is caught and pulled back with the fader shut
//   Hydroplane  a release with the hand dragging lightly on it (about 30 slow-downs a second), no fader
//   Routine     two bars: baby, chirp, transformer, 2-click flare, crab, tear, release

#pragma once

#include <array>
#include <cstdint>
#include <vector>

namespace chz {

constexpr int kNumPatterns = 16;
constexpr float kUnitsPerQuarter = 48.0f;

inline const char* patternName(int i)
{
    static const char* const n[kNumPatterns] = { "Baby", "Forward", "Backward", "Chirp", "Tear", "Transformer",
                                                 "1-Click Flare", "2-Click Flare", "Orbit", "Crab", "Twiddle",
                                                 "Scribble", "Drag", "Release", "Hydroplane", "Routine" };
    return (i >= 0 && i < kNumPatterns) ? n[i] : "?";
}

enum SegKind : uint8_t { kHand, kHold, kLin, kRelease, kHydro, kSpin };

struct Seg
{
    float u0, u1;      // start and end, units
    float p;           // target position (share of Reach); unused by Hold / Release / Hydro / Spin
    uint8_t kind;
};

struct GateEv
{
    float u;
    bool open;
};

struct Pattern
{
    float len = 48.0f;
    bool gate0 = true;               // the fader at u = 0, before the first event
    std::vector<Seg> segs;           // contiguous, sorted, covering [0, len)
    std::vector<GateEv> gates;       // sorted
};

namespace detail {

inline void hand(Pattern& p, float u0, float u1, float to, uint8_t kind = kHand) { p.segs.push_back({ u0, u1, to, kind }); }
inline void gate(Pattern& p, float u, bool open) { p.gates.push_back({ u, open }); }

inline Pattern baby()
{
    Pattern p; p.len = 24; p.gate0 = true;
    hand(p, 0, 12, 1); hand(p, 12, 24, 0);
    return p;
}
inline Pattern forward()
{
    Pattern p; p.len = 24; p.gate0 = true;
    hand(p, 0, 9, 1); hand(p, 9, 12, 1, kHold); hand(p, 12, 22, 0); hand(p, 22, 24, 0, kHold);
    gate(p, 9.5f, false); gate(p, 23.0f, true);
    return p;
}
inline Pattern backward()
{
    Pattern p; p.len = 24; p.gate0 = false;
    hand(p, 0, 10, 1); hand(p, 10, 12, 1, kHold); hand(p, 12, 21, 0); hand(p, 21, 24, 0, kHold);
    gate(p, 11.0f, true); gate(p, 21.5f, false);
    return p;
}
inline Pattern chirp()
{
    Pattern p; p.len = 24; p.gate0 = true;
    hand(p, 0, 10, 1); hand(p, 10, 20, 0); hand(p, 20, 24, 0, kHold);
    gate(p, 3.5f, false); gate(p, 14.5f, true);
    return p;
}
inline Pattern tear()
{
    Pattern p; p.len = 48; p.gate0 = true;
    hand(p, 0, 14, 1); hand(p, 14, 22, 0.45f); hand(p, 22, 28, 0.45f, kHold); hand(p, 28, 36, 0);
    hand(p, 36, 48, 0, kHold);
    return p;
}
inline Pattern transformer()
{
    Pattern p; p.len = 96; p.gate0 = false;
    hand(p, 0, 46, 1); hand(p, 46, 50, 1, kHold); hand(p, 50, 94, 0); hand(p, 94, 96, 0, kHold);
    for (int k = 1; k <= 7; ++k) { gate(p, 6.0f * k + 0.5f, true); gate(p, 6.0f * k + 3.5f, false); }
    for (int k = 9; k <= 15; ++k) { gate(p, 6.0f * k + 0.5f, true); gate(p, 6.0f * k + 3.5f, false); }
    return p;
}
inline Pattern flare1()
{
    Pattern p; p.len = 24; p.gate0 = true;
    hand(p, 0, 12, 1); hand(p, 12, 24, 0);
    gate(p, 5.25f, false); gate(p, 6.75f, true);
    return p;
}
inline Pattern flare2()
{
    Pattern p; p.len = 48; p.gate0 = true;
    hand(p, 0, 24, 1); hand(p, 24, 48, 0);
    gate(p, 7.0f, false); gate(p, 8.5f, true); gate(p, 15.0f, false); gate(p, 16.5f, true);
    return p;
}
inline Pattern orbit()
{
    Pattern p = flare2();
    gate(p, 31.0f, false); gate(p, 32.5f, true); gate(p, 39.0f, false); gate(p, 40.5f, true);
    return p;
}
inline Pattern crab()
{
    Pattern p; p.len = 48; p.gate0 = false;
    hand(p, 0, 24, 1); hand(p, 24, 48, 0);
    for (int half = 0; half < 2; ++half)
        for (int k = 0; k < 4; ++k)
        {
            const float u = 24.0f * half + 3.0f + 5.0f * k;
            gate(p, u, true); gate(p, u + 2.0f, false);
        }
    return p;
}
inline Pattern twiddle()
{
    Pattern p; p.len = 24; p.gate0 = false;
    hand(p, 0, 12, 1); hand(p, 12, 24, 0);
    for (float base : { 0.0f, 12.0f })
    {
        gate(p, base + 1.0f, true); gate(p, base + 4.0f, false);
        gate(p, base + 6.5f, true); gate(p, base + 9.5f, false);
    }
    return p;
}
inline Pattern scribble()
{
    Pattern p; p.len = 48; p.gate0 = true;
    bool up = true;
    float u = 0.0f;
    while (u < 39.0f - 1e-3f)
    {
        const float u1 = u + 3.0f;
        const float drift = 0.6f * u1 / 39.0f;
        hand(p, u, u1, drift + (up ? 0.12f : 0.0f));
        up = !up;
        u = u1;
    }
    hand(p, 39.0f, 46.0f, 0); hand(p, 46.0f, 48.0f, 0, kHold);
    gate(p, 39.5f, false); gate(p, 47.0f, true);
    return p;
}
inline Pattern drag()
{
    Pattern p; p.len = 96; p.gate0 = true;
    hand(p, 0, 44, 0.55f); hand(p, 44, 48, 0.55f, kHold); hand(p, 48, 92, 0); hand(p, 92, 96, 0, kHold);
    return p;
}
inline Pattern release()
{
    Pattern p; p.len = 48; p.gate0 = true;
    hand(p, 0, 30, 0, kRelease); hand(p, 30, 40, 0); hand(p, 40, 48, 0, kHold);
    gate(p, 30.5f, false); gate(p, 46.0f, true);
    return p;
}
inline Pattern hydroplane()
{
    Pattern p; p.len = 48; p.gate0 = true;
    hand(p, 0, 34, 0, kHydro); hand(p, 34, 44, 0); hand(p, 44, 48, 0, kHold);
    gate(p, 34.5f, false); gate(p, 46.0f, true);
    return p;
}
inline void append(Pattern& dst, const Pattern& src, float at)
{
    dst.gates.push_back({ at, src.gate0 });   // each part starts with its own fader
    for (const Seg& s : src.segs) dst.segs.push_back({ s.u0 + at, s.u1 + at, s.p, s.kind });
    for (const GateEv& g : src.gates) dst.gates.push_back({ g.u + at, g.open });
}
inline Pattern routine()
{
    Pattern p; p.len = 0; p.gate0 = true;
    auto add = [&](const Pattern& s, int times) { for (int k = 0; k < times; ++k) { append(p, s, p.len); p.len += s.len; } };
    add(baby(), 2); add(chirp(), 2); add(transformer(), 1); add(flare2(), 1); add(crab(), 1); add(tear(), 1);
    add(release(), 1);
    return p;
}

}  // namespace detail

inline std::array<Pattern, kNumPatterns> buildPatterns()
{
    using namespace detail;
    return { baby(), forward(), backward(), chirp(), tear(), transformer(), flare1(), flare2(), orbit(), crab(),
             twiddle(), scribble(), drag(), release(), hydroplane(), routine() };
}

}  // namespace chz
