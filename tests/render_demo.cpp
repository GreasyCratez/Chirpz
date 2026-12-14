// render_demo.cpp - renders docs/demo: a boom-bap loop dry, then through a few Chirpz programs with the MPC's
// transport running, into one stereo WAV, so the scratches can be heard before the plugin is installed. Uses the
// same engine, patterns and programs the plugin ships; the loop is the synthesised one the tests use (no samples).
// Build and run (from the project folder):
//   g++ -std=c++17 -O2 -Isrc -Itests tests/render_demo.cpp -o build/render_demo && ./build/render_demo build/chirpz-demo.wav
//
// SPDX-License-Identifier: MIT
#include "chirp_engine.h"
#include "chirp_params.h"
#include "chirp_programs.h"
#include "test_signals.h"

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

using namespace chz;
static const float FS = 44100.0f;      // the MPC's rate
static const double BPM = 92.0;

static const chp::ProgDef* prog(const char* name)
{
    for (const auto& p : chp::programs()) if (std::strcmp(p.name, name) == 0) return &p;
    std::fprintf(stderr, "no program %s\n", name);
    return nullptr;
}

int main(int argc, char** argv)
{
    const char* out = argc > 1 ? argv[1] : "chirpz-demo.wav";
    std::vector<float> L, R;
    const int gap = (int)(0.5f * FS);
    auto silence = [&](int n) { L.insert(L.end(), (size_t)n, 0.0f); R.insert(R.end(), (size_t)n, 0.0f); };

    // 1. two bars of the loop, dry
    {
        const tsig::Stereo x = tsig::loop(FS, BPM, 2);
        L.insert(L.end(), x.l.begin(), x.l.end());
        R.insert(R.end(), x.r.begin(), x.r.end());
        silence(gap);
        std::printf("%-24s %5.1f s\n", "Dry loop", (float)L.size() / FS);
    }
    // 2. programs, four bars each, the MPC playing from bar 1 (each fills at least once in four bars)
    const char* names[] = { "Boom Bap Chirps", "Baby Steps", "Flare Session", "Transformer Funk", "Crab Walk",
                            "Scribble Hats", "Battle Routine", "Bent: Gritty Reverse" };
    for (const char* nm : names)
    {
        const chp::ProgDef* p = prog(nm);
        if (!p) return 1;
        const std::vector<float> v = chp::programValues(*p);
        Engine e;
        e.prepare(FS);
        e.reset();
        e.set(chp::toSettings(v.data()));
        const tsig::Stereo x = tsig::loop(FS, BPM, 4);
        const int n = (int)x.size();
        std::vector<float> l((size_t)n), r((size_t)n);
        Clock clk;
        clk.running = true;
        clk.tempoValid = true;
        clk.bpm = BPM;
        const double qps = BPM / 60.0 / FS;            // quarter notes per sample
        for (int i = 0; i < n; i += 256)
        {
            const int m = std::min(256, n - i);
            clk.ppq = (double)i * qps;
            clk.barStartPpq = std::floor(clk.ppq / 4.0) * 4.0;
            e.process(x.l.data() + i, x.r.data() + i, l.data() + i, r.data() + i, m, clk);
        }
        L.insert(L.end(), l.begin(), l.end()); R.insert(R.end(), r.begin(), r.end());
        silence(gap);
        std::printf("%-24s %5.1f s\n", nm, (float)L.size() / FS);
    }

    // 16-bit stereo WAV
    FILE* f = std::fopen(out, "wb");
    if (!f) return 1;
    const uint32_t frames = (uint32_t)L.size(), dataBytes = frames * 4, rate = (uint32_t)FS, byteRate = rate * 4;
    const uint16_t fmt = 1, ch = 2, align = 4, bits = 16;
    const uint32_t riffSize = 36 + dataBytes, fmtSize = 16;
    std::fwrite("RIFF", 1, 4, f); std::fwrite(&riffSize, 4, 1, f); std::fwrite("WAVEfmt ", 1, 8, f);
    std::fwrite(&fmtSize, 4, 1, f); std::fwrite(&fmt, 2, 1, f); std::fwrite(&ch, 2, 1, f); std::fwrite(&rate, 4, 1, f);
    std::fwrite(&byteRate, 4, 1, f); std::fwrite(&align, 2, 1, f); std::fwrite(&bits, 2, 1, f);
    std::fwrite("data", 1, 4, f); std::fwrite(&dataBytes, 4, 1, f);
    float pk = 0.0f;
    for (uint32_t i = 0; i < frames; ++i)
    {
        pk = std::max(pk, std::max(std::fabs(L[i]), std::fabs(R[i])));
        const int16_t a = (int16_t)std::lround(std::clamp(L[i], -1.0f, 1.0f) * 32767.0f);
        const int16_t b = (int16_t)std::lround(std::clamp(R[i], -1.0f, 1.0f) * 32767.0f);
        std::fwrite(&a, 2, 1, f); std::fwrite(&b, 2, 1, f);
    }
    std::fclose(f);
    std::printf("wrote %s: %.1f s, peak %.2f\n", out, (float)frames / FS, pk);
    return pk < 1.0f ? 0 : 1;
}
