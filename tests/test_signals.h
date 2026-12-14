// test_signals.h - a small boom-bap loop for the tests and the demo: kick, snare, hats and a sung "ahh" stab, all
// synthesised here (no samples), so the scratches have a drum hit and a vocal to grab.
//
// SPDX-License-Identifier: MIT
#pragma once

#include "chirp_engine.h"

#include <algorithm>
#include <cmath>
#include <vector>

namespace tsig {

struct Stereo
{
    std::vector<float> l, r;
    explicit Stereo(size_t n = 0) : l(n, 0.0f), r(n, 0.0f) {}
    size_t size() const { return l.size(); }
};

inline void kick(Stereo& x, size_t at, float fs, float amp)
{
    double ph = 0.0;
    const int n = (int)(0.35f * fs);
    for (int i = 0; i < n && at + (size_t)i < x.size(); ++i)
    {
        const float t = (float)i / fs;
        const float f = 48.0f + 110.0f * std::exp(-t * 28.0f);
        ph += 2.0 * 3.14159265358979 * f / fs;
        const float y = amp * (float)std::sin(ph) * std::exp(-t * 7.5f) * std::min(1.0f, (float)i / 24.0f);
        x.l[at + (size_t)i] += y; x.r[at + (size_t)i] += y;
    }
}

inline void snare(Stereo& x, size_t at, float fs, float amp, chz::Rng& g)
{
    const int n = (int)(0.25f * fs);
    float lp = 0.0f;
    for (int i = 0; i < n && at + (size_t)i < x.size(); ++i)
    {
        const float t = (float)i / fs;
        const float nz = g.bi();
        lp += 0.45f * (nz - lp);
        const float noise = (nz - lp) * std::exp(-t * 16.0f);
        const float body = (float)std::sin(2.0 * 3.14159265358979 * 190.0 * t) * std::exp(-t * 30.0f);
        const float y = amp * (0.55f * noise + 0.6f * body) * std::min(1.0f, (float)i / 12.0f);
        x.l[at + (size_t)i] += y; x.r[at + (size_t)i] += y * 0.96f;
    }
}

inline void hat(Stereo& x, size_t at, float fs, float amp, chz::Rng& g)
{
    const int n = (int)(0.05f * fs);
    float z = 0.0f;
    for (int i = 0; i < n && at + (size_t)i < x.size(); ++i)
    {
        const float t = (float)i / fs;
        const float nz = g.bi();
        const float hp = nz - z; z = nz;
        const float y = amp * hp * std::exp(-t * 90.0f);
        x.l[at + (size_t)i] += y * 0.8f; x.r[at + (size_t)i] += y;
    }
}

// A sung "ahh": a sawtooth at `hz` through two formant resonators (about 750 and 1150 Hz), a quick attack.
inline void ahh(Stereo& x, size_t at, float fs, float hz, float dur, float amp)
{
    struct Bp { float b0, a1, a2, y1 = 0, y2 = 0; };
    auto mk = [&](float f, float q) {
        const float w = 2.0f * 3.14159265f * f / fs, r = std::exp(-w / (2.0f * q));
        Bp b{ (1.0f - r * r) * 0.5f, 2.0f * r * std::cos(w), -r * r };
        return b;
    };
    Bp f1 = mk(750.0f, 8.0f), f2 = mk(1150.0f, 9.0f), f3 = mk(2600.0f, 12.0f);
    const int n = (int)(dur * fs);
    float ph = 0.0f;
    for (int i = 0; i < n && at + (size_t)i < x.size(); ++i)
    {
        const float t = (float)i / fs;
        const float vib = 1.0f + 0.012f * std::sin(2.0f * 3.14159265f * 5.5f * t);
        ph += hz * vib / fs; if (ph >= 1.0f) ph -= 1.0f;
        const float saw = 2.0f * ph - 1.0f;
        auto run = [&](Bp& b) { const float y = b.b0 * saw + b.a1 * b.y1 + b.a2 * b.y2; b.y2 = b.y1; b.y1 = y; return y; };
        const float env = std::min(1.0f, t / 0.012f) * std::exp(-t * 2.2f) * (i > n - 400 ? (float)(n - i) / 400.0f : 1.0f);
        const float y = amp * env * (run(f1) + 0.7f * run(f2) + 0.3f * run(f3)) * 3.0f;
        x.l[at + (size_t)i] += y; x.r[at + (size_t)i] += y;
    }
}

// `bars` bars of 4/4 at `bpm`: kick on 1, 3 and the last 16th, snare on 2 and 4, 8th hats, an "ahh" on the "and" of 2.
inline Stereo loop(float fs, double bpm, int bars, float gain = 1.0f)
{
    const double spq = 60.0 / bpm * fs;
    Stereo x((size_t)(bars * 4 * spq) + 1);
    chz::Rng g(77u);
    for (int b = 0; b < bars; ++b)
    {
        const double s = b * 4 * spq;
        kick(x, (size_t)(s), fs, 0.55f);
        kick(x, (size_t)(s + 2.5 * spq), fs, 0.45f);
        kick(x, (size_t)(s + 3.75 * spq), fs, 0.30f);
        snare(x, (size_t)(s + spq), fs, 0.42f, g);
        snare(x, (size_t)(s + 3 * spq), fs, 0.42f, g);
        for (int h = 0; h < 8; ++h) hat(x, (size_t)(s + h * 0.5 * spq), fs, (h % 2 ? 0.10f : 0.16f), g);
        ahh(x, (size_t)(s + 1.5 * spq), fs, b % 2 ? 196.0f : 220.0f, 0.42f, 0.30f);
    }
    float pk = 1e-9f;                                   // the loop peaks at 0.6 x gain (about -4.4 dBFS at gain 1)
    for (size_t i = 0; i < x.size(); ++i) pk = std::max(pk, std::max(std::fabs(x.l[i]), std::fabs(x.r[i])));
    for (size_t i = 0; i < x.size(); ++i) { x.l[i] *= 0.6f * gain / pk; x.r[i] *= 0.6f * gain / pk; }
    return x;
}

}  // namespace tsig
