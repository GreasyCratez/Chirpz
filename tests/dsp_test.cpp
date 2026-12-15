// DSP tests for src/chirp_engine.h, src/chirp_patterns.h and the factory programs in src/chirp_programs.h (no plugin
// framework). Build: python tools/run_tests.py (or tools/build_all.py). On Linux, tools/check_linux.sh runs it under
// ASan/UBSan.
//
// What it checks: bypass is the input bit for bit (and the BYPASS crossfade lands on it); Bend off is bit-identical
// whatever the bends say; the 16 patterns are well formed and shaped as the scratches are taught (flare clicks, orbit,
// crab and twiddle taps, a transformer that never opens at a turn); every pattern makes the number of sounds that
// scratch makes, in time with the MPC; FILL comes in exactly where it should and the track is untouched outside it;
// the SCRATCH footswitch starts on the QUANTIZE step; RATE doubles and halves; HAMSTER flips the fader; HOLD keeps the
// record; a release catches the platter at its SPEED and PITCH; SNAP finds the hit; fader cuts and caught records never click;
// a stopped MPC still scratches at its tempo; in-place buffers; the defaults and every factory program level-matched
// against bypass, finite, under full scale and not silent; a 25 s fuzz; and a CPU figure.
#include "chirp_engine.h"
#include "chirp_params.h"
#include "chirp_programs.h"
#include "test_signals.h"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <functional>
#include <memory>
#include <string>
#include <vector>

using namespace chz;
static int fails = 0;
#define CHECK(c, ...) do { if (!(c)) { ++fails; std::printf("FAIL line %d: ", __LINE__); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)

static const float FS = 44100.0f;
static const int B = 128;
using Sig = std::vector<float>;

static float db(float a) { return 20.0f * std::log10(std::max(a, 1e-9f)); }

// The MPC's transport, advanced block by block.
struct Transport
{
    bool playing = true;
    double bpm = 90.0, ppq = 0.0;
    int num = 4;
    Clock at() const
    {
        Clock c;
        c.running = playing; c.tempoValid = true; c.bpm = bpm; c.ppq = ppq; c.num = num; c.den = 4;
        c.barStartPpq = std::floor(ppq / num + 1e-9) * num;
        return c;
    }
};

struct Run
{
    std::unique_ptr<Engine> e{ new Engine() };
    Sig L, R;
    Transport t;
    explicit Run(const Settings& s, float fs = FS) { e->set(s); e->prepare(fs); e->reset(); }
    void feed(const Sig& inl, const Sig& inr, const Settings& s, int blk = B)
    {
        const int n = (int)inl.size();
        L.assign((size_t)n, 0.0f); R.assign((size_t)n, 0.0f);
        for (int i = 0; i < n; i += blk)
        {
            const int m = std::min(blk, n - i);
            e->set(s);
            e->process(inl.data() + i, inr.data() + i, L.data() + i, R.data() + i, m, t.at());
            t.ppq += (double)m * t.bpm / (60.0 * FS);
        }
    }
    void feed(const Sig& mono, const Settings& s) { feed(mono, mono, s); }
    static float rms(const Sig& x, int from, int to)
    {
        double s = 0;
        from = std::max(0, from); to = std::min((int)x.size(), to);
        for (int i = from; i < to; ++i) s += (double)x[(size_t)i] * x[(size_t)i];
        return (float)std::sqrt(s / std::max(1, to - from));
    }
    float rmsLR(int from, int to) const { const float a = rms(L, from, to), b = rms(R, from, to); return std::sqrt(0.5f * (a * a + b * b)); }
    float peak() const { float p = 0; for (size_t i = 0; i < L.size(); ++i) p = std::max(p, std::max(std::fabs(L[i]), std::fabs(R[i]))); return p; }
    bool finite(float lim = 1.0001f) const
    {
        for (size_t i = 0; i < L.size(); ++i)
            if (!std::isfinite(L[i]) || !std::isfinite(R[i]) || std::fabs(L[i]) > lim || std::fabs(R[i]) > lim) return false;
        return true;
    }
};

static int spq(double bpm = 90.0) { return (int)std::lround(60.0 / bpm * FS); }   // samples per quarter

static Sig sine(float hz, float amp, int n)
{
    Sig x((size_t)n);
    for (int i = 0; i < n; ++i) x[(size_t)i] = amp * std::sin(2.0f * kPi * hz * (float)i / FS);
    return x;
}

// A clean deck for measuring the hand: Beat off, no feel, no snap, fill = the second bar of every two.
static Settings bare(int pattern)
{
    Settings s;
    s.pattern = pattern; s.beat = 0.0f; s.feel = 0.0f; s.snap = false; s.fill = 6; s.grab = 3; s.cue = 0.0f;
    return s;
}

// Sound onsets in x[from, to): what is heard, so first a 2-pole high-pass at 250 Hz (a record slowed to a crawl is a
// subsonic rumble, not a sound), then a 4 ms RMS (1 ms for the fastest strokes) every 1 ms crossing up through `on`
// (re-armed below `off`).
static std::vector<int> onsets(const Sig& x0, int from, int to, float on, float off, int winMs = 4)
{
    Sig x(x0.size(), 0.0f);
    {
        const float w = std::tan(kPi * 300.0f / FS), k = 1.41421356f, n = 1.0f / (1.0f + k * w + w * w);
        const float b0 = n, b1 = -2.0f * n, a1 = 2.0f * (w * w - 1.0f) * n, a2 = (1.0f - k * w + w * w) * n;
        float x1 = 0, x2 = 0, y1 = 0, y2 = 0;
        for (size_t i = 0; i < x0.size(); ++i)
        {
            const float y = b0 * x0[i] + b1 * x1 + b0 * x2 - a1 * y1 - a2 * y2;
            x2 = x1; x1 = x0[i]; y2 = y1; y1 = y; x[i] = y;
        }
    }
    std::vector<int> o;
    const int fr = (int)(0.001f * FS);
    bool up = false;
    for (int i = from; i + winMs * fr <= to; i += fr)
    {
        const float r = Run::rms(x, i, i + winMs * fr);
        if (!up && r > on) { up = true; o.push_back(i); }
        else if (up && r < off) up = false;
    }
    return o;
}

// Zero-crossing frequency of x[from, to).
static float zcHz(const Sig& x, int from, int to)
{
    int z = 0, first = -1, last = -1;
    for (int i = from + 1; i < to; ++i)
        if (x[(size_t)i - 1] < 0.0f && x[(size_t)i] >= 0.0f) { if (first < 0) first = i; last = i; ++z; }
    return z > 1 ? (float)(z - 1) * FS / (float)(last - first) : 0.0f;
}

// The largest 1 ms burst of energy above ~8 kHz (a 4th difference), in dB against the input's level `amp`.
static float clickDb(const Sig& x, int from, int to, float amp)
{
    float worst = 0.0f;
    const int fr = (int)(0.001f * FS);
    for (int i = std::max(from, 4); i + fr <= to; i += fr / 2)
    {
        double s = 0.0;
        for (int k = i; k < i + fr; ++k)
        {
            const float d = x[(size_t)k] - 4.0f * x[(size_t)k - 1] + 6.0f * x[(size_t)k - 2] - 4.0f * x[(size_t)k - 3] + x[(size_t)k - 4];
            s += (double)d * d;
        }
        worst = std::max(worst, (float)std::sqrt(s / fr));
    }
    return db(worst / amp);
}

int main()
{
    const int Q = spq(), BAR = 4 * Q;

    // ---- 1. bypass is the input, bit for bit ------------------------------------------------------------------------
    {
        Settings s; s.engage = false; s.fill = 7; s.scratch = true;
        const tsig::Stereo x = tsig::loop(FS, 90.0, 4);
        Run r(s);
        r.feed(x.l, x.r, s);
        bool same = true;
        for (size_t i = 0; i < x.l.size(); ++i) same = same && r.L[i] == x.l[i] && r.R[i] == x.r[i];
        CHECK(same, "bypass is not the input");
        // engaging and bypassing again: 5 ms crossfades, then the input bit for bit
        Settings on; on.fill = 7;
        Run r2(on);
        Sig ol, orr;
        const int half = (int)x.l.size() / 2;
        r2.feed(Sig(x.l.begin(), x.l.begin() + half), Sig(x.r.begin(), x.r.begin() + half), on);
        Settings off = on; off.engage = false;
        Sig tl(x.l.begin() + half, x.l.end()), tr(x.r.begin() + half, x.r.end());
        r2.feed(tl, tr, off);
        bool tail = true;
        for (size_t i = (size_t)(0.006f * FS); i < tl.size(); ++i) tail = tail && r2.L[i] == tl[i] && r2.R[i] == tr[i];
        CHECK(tail, "after the BYPASS crossfade the output is not the input");
        std::printf("bypass: bit exact, and 6 ms after the footswitch\n");
    }

    // ---- 2. Bend off is bit-identical, whatever the bends say ----------------------------------------------------------
    {
        const tsig::Stereo x = tsig::loop(FS, 90.0, 8);
        for (int pat : { 3, 13, 15 })
        {
            Settings a = bare(pat); a.beat = 80.0f; a.feel = 30.0f; a.fill = 5;
            Settings b = a;
            b.bWow = 127; b.bSkip = 100; b.bDrag = 90; b.bGrit = 127; b.bStatic = 127; b.bBounce = 127; b.bFlip = 2;
            Run ra(a), rb(b);
            ra.feed(x.l, x.r, a); rb.feed(x.l, x.r, b);
            bool same = true;
            for (size_t i = 0; i < x.l.size(); ++i) same = same && ra.L[i] == rb.L[i] && ra.R[i] == rb.R[i];
            CHECK(same, "Bend off is not bit-identical (pattern %s)", patternName(pat));
            // and with Bend up, the bends do something
            Settings c = b; c.bend = true;
            Run rc(c);
            rc.feed(x.l, x.r, c);
            double diff = 0.0;
            for (size_t i = 0; i < x.l.size(); ++i) diff += std::fabs(rc.L[i] - ra.L[i]);
            CHECK(diff > 1.0, "Bend up changes nothing (pattern %s)", patternName(pat));
            CHECK(rc.finite(), "Bend up: not finite / over full scale (pattern %s)", patternName(pat));
        }
        std::printf("bend: off is bit-identical, up changes the sound\n");
    }

    // ---- 3. the patterns are well formed and shaped like the real scratches --------------------------------------------
    {
        const auto pats = buildPatterns();
        for (int k = 0; k < kNumPatterns; ++k)
        {
            const Pattern& p = pats[(size_t)k];
            bool ok = !p.segs.empty() && p.segs.front().u0 == 0.0f && std::fabs(p.segs.back().u1 - p.len) < 1e-4f;
            for (size_t i = 1; i < p.segs.size(); ++i) ok = ok && std::fabs(p.segs[i].u0 - p.segs[i - 1].u1) < 1e-4f && p.segs[i].u1 > p.segs[i].u0;
            for (size_t i = 1; i < p.gates.size(); ++i) ok = ok && p.gates[i].u >= p.gates[i - 1].u;
            for (const GateEv& g : p.gates) ok = ok && g.u >= 0.0f && g.u < p.len;
            CHECK(ok, "pattern %s is not well formed", patternName(k));
            CHECK(std::fmod(p.len, 12.0f) == 0.0f, "pattern %s is not a whole number of 1/16s", patternName(k));
            // the hand ends where it started, so the pattern loops without a jump
            bool closes = true;
            for (const Seg& s : p.segs) if (s.kind == kRelease || s.kind == kHydro) closes = false;
            if (closes) { float last = 0.0f; for (const Seg& s : p.segs) if (s.kind == kHand) last = s.p; CHECK(std::fabs(last) < 1e-4f, "pattern %s does not return the record", patternName(k)); }
        }
        // closes mid-stroke: a 1-click flare has 1 in the push, a 2-click flare 2, an orbit 2 each way
        auto closesIn = [&](const Pattern& p, float u0, float u1) { int c = 0; for (const GateEv& g : p.gates) if (!g.open && g.u > u0 && g.u < u1) ++c; return c; };
        CHECK(closesIn(pats[6], 0, 12) == 1 && closesIn(pats[6], 12, 24) == 0, "1-click flare clicks");
        CHECK(closesIn(pats[7], 0, 24) == 2 && closesIn(pats[7], 24, 48) == 0, "2-click flare clicks");
        CHECK(closesIn(pats[8], 0, 24) == 2 && closesIn(pats[8], 24, 48) == 2, "orbit clicks");
        auto opensIn = [&](const Pattern& p, float u0, float u1) { int c = 0; for (const GateEv& g : p.gates) if (g.open && g.u >= u0 && g.u < u1) ++c; return c; };
        CHECK(opensIn(pats[9], 0, 24) == 4 && opensIn(pats[9], 24, 48) == 4, "crab: 4 finger taps a stroke");
        CHECK(opensIn(pats[10], 0, 12) == 2 && opensIn(pats[10], 12, 24) == 2, "twiddle: 2 taps a stroke");
        {   // scribble: tiny strokes, 1/64 each way (8 back-and-forths a beat)
            int strokes = 0;
            for (const Seg& sg : pats[11].segs) if (sg.kind == kHand && sg.u1 - sg.u0 <= 3.0f + 1e-4f) ++strokes;
            CHECK(strokes >= 12, "scribble: %d tiny strokes", strokes);
        }
        // the transformer is never open at a turn of the record
        {
            const Pattern& p = pats[5];
            bool open = p.gate0, okT = true;
            size_t gi = 0;
            for (float u = 0.0f; u < p.len; u += 0.05f)
            {
                while (gi < p.gates.size() && p.gates[gi].u <= u) open = p.gates[gi++].open;
                const bool turn = (u >= 45.75f && u <= 50.25f) || u >= 93.75f || u <= 0.25f;
                if (turn && open) okT = false;
            }
            CHECK(okT, "the transformer is open at a turn");
        }
        std::printf("patterns: well formed; flares, orbit, crab, twiddle and transformer shaped as taught\n");
    }

    // ---- 4. every pattern makes the sounds that scratch makes, in time ------------------------------------------------
    {
        // a held tone on the record: every sound is the hand's (a record at rest is silent), so sounds = strokes heard
        const int n = 4 * BAR;
        Sig x = sine(1000.0f, 0.5f, n);
        // a gap around the fill's start, so its first sound is an onset and not the beat ducking out
        for (int i = BAR - (int)(0.03f * FS); i < BAR + (int)(0.03f * FS); ++i) x[(size_t)i] = 0.0f;
        struct Want { int pat; int lo, hi; };
        // sounds in one bar at Rate Normal (192 units): baby 2 per 1/8, chirp 2 per 1/8, forward / backward 1 per 1/8,
        // tear 3 per 1/4, transformer up to 14 cuts per half note, 1-click flare 3 per 1/8, 2-click flare 4 per 1/4,
        // orbit 6 per 1/4, crab 8 per 1/4, twiddle 4 per 1/8, drag 2 per half note, release and hydroplane 1 per 1/4.
        const Want want[] = { { 0, 16, 16 }, { 1, 8, 8 }, { 2, 8, 8 }, { 3, 16, 16 }, { 4, 12, 12 }, { 5, 24, 28 },
                              { 6, 24, 24 }, { 7, 16, 16 }, { 8, 24, 24 }, { 9, 32, 32 }, { 10, 32, 32 }, { 11, 40, 64 },
                              { 12, 4, 4 }, { 13, 4, 4 }, { 14, 4, 8 }, { 15, 14, 40 } };
        for (const Want& w : want)
        {
            Settings s = bare(w.pat);
            if (w.pat == 12) s.reach = 127.0f;   // a drag is slow: at full reach its peak is 0.85x speed, at noon a rumble
            Run r(s);
            r.feed(x, s);
            const std::vector<int> o = onsets(r.L, BAR, 2 * BAR, 0.10f, 0.03f, w.pat == 11 ? 1 : 4);   // scribble: 24 turns a second
            CHECK((int)o.size() >= w.lo && (int)o.size() <= w.hi, "pattern %s: %d sounds in a bar, want %d..%d", patternName(w.pat), (int)o.size(), w.lo, w.hi);
            // outside the fill, the track is untouched (Level 100 is unity: bit for bit)
            bool same = true;
            for (int i = 0; i < BAR; ++i) same = same && r.L[(size_t)i] == x[(size_t)i];
            for (int i = 2 * BAR + (int)(0.012f * FS); i < 3 * BAR; ++i) same = same && r.L[(size_t)i] == x[(size_t)i];
            CHECK(same, "pattern %s: the track is changed outside the fill", patternName(w.pat));
            if (w.pat == 0)
            {   // baby: one sound a 1/16, starting on the grid
                bool grid = o.size() == 16;
                for (size_t k = 0; grid && k < o.size(); ++k)
                    grid = std::abs((o[k] - BAR) - (int)k * Q / 4) < (int)(0.030f * FS);
                CHECK(grid, "baby strokes are off the 1/16 grid");
            }
            std::printf("  %-13s %2d sounds a bar\n", patternName(w.pat), (int)o.size());
            if (std::getenv("CHIRPZ_VERBOSE")) { for (int on : o) std::printf(" %.2f", (double)(on - BAR) / (Q / 4)); std::printf("\n"); }
        }
        // RATE: double time doubles the sounds, half time halves them
        for (int rate : { 0, 2 })
        {
            Settings s = bare(0); s.rate = rate; s.reach = rate == 2 ? 40.0f : 80.0f;   // fast babies are short
            Run r(s);
            r.feed(x, s);
            const int c = (int)onsets(r.L, BAR, 2 * BAR, 0.10f, 0.03f, rate == 2 ? 1 : 4).size();
            CHECK(c == (rate == 2 ? 32 : 8), "baby at rate %d: %d sounds", rate, c);
        }
        // HAMSTER: forward with the fader reversed is heard on the pull, late in the 1/8
        {
            Settings s = bare(1), h = s; h.hamster = true;
            Run a(s), b(h);
            a.feed(x, s); b.feed(x, h);
            const std::vector<int> oa = onsets(a.L, BAR, 2 * BAR, 0.10f, 0.03f), ob = onsets(b.L, BAR, 2 * BAR, 0.10f, 0.03f);
            const int pa = oa.empty() ? -1 : (oa[0] - BAR) % (Q / 2), pb = ob.empty() ? -1 : (ob[0] - BAR) % (Q / 2);
            CHECK(pa >= 0 && pa < Q / 8 && pb > Q / 6, "hamster: forward starts at %d, hamster at %d samples into the 1/8", pa, pb);
        }
        std::printf("timing: patterns, rate and hamster in time with the MPC\n");
    }

    // ---- 5. FILL windows and the SCRATCH footswitch ----------------------------------------------------------------
    {
        const Sig x = sine(440.0f, 0.5f, 9 * BAR);
        struct F { int fill; int bars; float beats; };
        const F fs[] = { { 1, 4, 1 }, { 2, 4, 2 }, { 3, 4, 4 }, { 4, 2, 1 }, { 7, 1, 1 }, { 8, 1, 2 }, { 9, 8, 4 } };
        for (const F& f : fs)
        {
            Settings s = bare(0); s.fill = f.fill;
            Run r(s);
            r.feed(x, s);
            bool ok = true;
            for (int bar = 0; bar < 8; ++bar)
            {
                const bool fillBar = (bar % f.bars) == f.bars - 1;
                const int start = (bar + 1) * BAR - (int)(f.beats * Q);
                // just before the fill: untouched; inside it: scratching (the output differs)
                const bool prevFill = ((bar + f.bars - 1) % f.bars) == f.bars - 1;
                const float before = (f.beats >= 4 && prevFill) ? Run::rms(x, start - Q / 4, start - 8) : Run::rms(r.L, start - Q / 4, start - 8);
                double d = 0.0;
                for (int i = start + Q / 8; i < (bar + 1) * BAR - Q / 8; ++i) d += std::fabs(r.L[(size_t)i] - x[(size_t)i]);
                const bool changed = d > 10.0;
                if (fillBar != changed) ok = false;
                if (std::fabs(before - Run::rms(x, start - Q / 4, start - 8)) > 1e-6f) ok = false;
            }
            CHECK(ok, "fill %s does not come in where it should", fillName(f.fill));
        }
        // SCRATCH latched at 1.3 quarters with QUANTIZE Beat: starts on beat 2 (ppq 2.0), keeps going
        {
            Settings s = bare(0); s.fill = 0;
            Run r(s);
            const int at = (int)(1.3 * Q);
            r.feed(Sig(x.begin(), x.begin() + at), s);
            const Sig pre = r.L;
            Settings on = s; on.scratch = true;
            Sig rest(x.begin() + at, x.begin() + 4 * BAR);
            r.feed(rest, on);
            int first = -1;
            for (int i = 0; i < (int)rest.size() && first < 0; ++i) if (r.L[(size_t)i] != rest[(size_t)i]) first = i + at;
            CHECK(first >= 2 * Q - 1 && first < 2 * Q + 8, "SCRATCH (Quantize Beat, pressed at 1.3) starts at %.3f quarters", (double)first / Q);
            const size_t c = onsets(r.L, (int)rest.size() - BAR, (int)rest.size(), 0.10f, 0.03f).size();
            CHECK(c >= 15 && c <= 17, "SCRATCH stopped (%d sounds in the last bar)", (int)c);
        }
        // a stopped MPC: the hand runs on its own clock at the last tempo (Fill Beat / Bar: once a bar)
        {
            Settings s = bare(0); s.fill = 7;
            Run r(s);
            r.t.playing = false;
            r.t.bpm = 90.0;
            r.feed(x, s);
            bool ok = true;
            for (int bar = 1; bar < 8; ++bar)
            {
                double pre = 0.0, in = 0.0;
                for (int i = bar * BAR + Q / 8; i < bar * BAR + 3 * Q - Q / 8; ++i) pre += std::fabs(r.L[(size_t)i] - x[(size_t)i]);
                for (int i = bar * BAR + 3 * Q + Q / 8; i < (bar + 1) * BAR - Q / 8; ++i) in += std::fabs(r.L[(size_t)i] - x[(size_t)i]);
                if (pre > 0.0 || in < 10.0) ok = false;
            }
            CHECK(ok, "stopped transport: the fills are not on the last beat of each bar of the free clock");
        }
        std::printf("fills: every window in place; SCRATCH quantized; free clock when the MPC is stopped\n");
    }

    // ---- 6. the record: HOLD, SNAP, the motor (SPEED, PITCH) -------------------------------------------------------
    {
        // HOLD: the second fill plays the record from the first, though the track has changed
        {
            tsig::Stereo a = tsig::loop(FS, 90.0, 4);
            const Sig other = sine(1000.0f, 0.4f, 4 * BAR);
            Sig in = a.l; in.insert(in.end(), other.begin(), other.end());
            for (int held : { 1, 0 })
            {
                Settings s = bare(3); s.fill = 3; s.hold = held != 0; s.grab = 3; s.snap = false;
                Run r(s);
                r.feed(in, s);
                double d = 0.0, e = 0.0;
                for (int i = 0; i < BAR; ++i)
                {
                    const float p = r.L[(size_t)(3 * BAR + i)], q = r.L[(size_t)(7 * BAR + i)];
                    d += std::fabs(p - q); e += std::fabs(p);
                }
                if (held) CHECK(d < 0.02 * e, "HOLD: the second fill differs from the first (%.4f of %.4f)", d, e);
                else CHECK(d > 0.2 * e, "no HOLD: the second fill should play the new track");
            }
        }
        // SNAP: a single hit 40 ms after the cue; the push starts on it, not 40 ms of silence early
        {
            Sig in((size_t)(2 * BAR), 0.0f);
            const int hit = BAR - 2 * Q + (int)(0.040f * FS);   // in the beat before the first fill
            for (int k = 0; k < (int)(0.08f * FS); ++k) in[(size_t)(hit + k)] = 0.6f * std::exp(-k / (0.02f * FS)) * std::sin(2.0f * kPi * 1200.0f * k / FS);
            float lead[2];
            for (int sn : { 0, 1 })
            {
                Settings s = bare(1); s.fill = 7; s.grab = 1; s.snap = sn != 0; s.reach = 60.0f;
                Run r(s);
                r.feed(in, s);
                const std::vector<int> o = onsets(r.L, BAR - Q, BAR, 0.02f, 0.008f);
                lead[sn] = o.empty() ? 1.0f : (float)(o[0] - (BAR - Q)) / FS;
            }
            CHECK(lead[1] < 0.012f && lead[0] > lead[1] + 0.008f, "SNAP: first sound %.1f ms (snap) vs %.1f ms (no snap)", lead[1] * 1000.0f, lead[0] * 1000.0f);
        }
        // the motor: a release reaches the platter's speed (33 / 45 / 78) and follows the pitch fader
        {
            const Sig in = sine(500.0f, 0.5f, 6 * spq(60.0) * 4);
            struct M { int speed; float pitch; float ratio; };
            const M ms[] = { { 0, 64.0f, 1.0f }, { 0, 127.0f, 1.08f }, { 0, 0.0f, 0.92f }, { 1, 64.0f, 1.35f } };
            for (const M& m : ms)
            {
                Settings s = bare(13); s.rate = 0; s.speed = m.speed; s.pitch = m.pitch; s.fill = 6;
                Run r(s);
                r.t.bpm = 60.0;
                r.feed(in, s);
                const int q60 = spq(60.0), b60 = 4 * q60;
                // the release runs 1.25 quarters at half rate (1.25 s); look at 0.4 .. 1.1 s into it
                const float hz = zcHz(r.L, b60 + (int)(0.4f * FS), b60 + (int)(1.1f * FS));
                CHECK(std::fabs(hz / (500.0f * m.ratio) - 1.0f) < 0.02f, "motor: speed %d pitch %.0f plays %.1f Hz, want %.1f", m.speed, m.pitch, hz, 500.0f * m.ratio);
                // and the slipmat drags it up to speed in about 0.12 s: around 0.06 s it is near half speed
                const float early = zcHz(r.L, b60 + (int)(0.04f * FS), b60 + (int)(0.08f * FS));
                CHECK(early > 0.30f * 500.0f * m.ratio && early < 0.60f * 500.0f * m.ratio, "motor: %.1f Hz at 0.06 s (too fast or too slow a start)", early);
            }
        }
        std::printf("record: hold, snap and the motor behave\n");
    }

    // ---- 7. no clicks: fader cuts, caught records, the needle at the record's edge -------------------------------
    {
        const Sig x = sine(220.0f, 0.5f, 4 * BAR);
        // the reference: a 220 Hz tone cut on and off with a plain switch, measured the same way
        Sig sw = x;
        for (int i = 0; i < (int)sw.size(); ++i) if ((i / 3000) % 2) sw[(size_t)i] = 0.0f;
        const float hard = clickDb(sw, 0, (int)sw.size(), 0.5f);
        float worst = -200.0f;
        const char* worstName = "";
        for (int pat = 0; pat < kNumPatterns; ++pat)
            for (int curve = 0; curve < 3; ++curve)
                for (int end = 0; end < 3; ++end)
                {
                    Settings s = bare(pat); s.curve = curve; s.end = end; s.fill = 6;
                    Run r(s);
                    r.feed(x, s);
                    const float c = clickDb(r.L, 0, (int)r.L.size(), 0.5f);
                    if (c > worst) { worst = c; worstName = patternName(pat); }
                }
        CHECK(worst < hard - 20.0f, "a click: %.1f dB above 8 kHz in %s (a hard switch is %.1f dB)", worst, worstName, hard);
        std::printf("clicks: worst burst above 8 kHz %.1f dB (%s), a hard switch %.1f dB\n", worst, worstName, hard);
    }

    // ---- 8. in place, any block size, other rates --------------------------------------------------------------------
    {
        const tsig::Stereo x = tsig::loop(FS, 90.0, 8);
        Settings s; s.fill = 5;
        Run a(s);
        a.feed(x.l, x.r, s);
        Run b(s);
        Sig l = x.l, r = x.r;
        int i = 0, k = 0;
        const int sizes[] = { 32, 512, 77, 256, 1, 129 };
        while (i < (int)l.size())
        {
            const int m = std::min(sizes[k++ % 6], (int)l.size() - i);
            b.e->set(s);
            b.e->process(l.data() + i, r.data() + i, l.data() + i, r.data() + i, m, b.t.at());
            b.t.ppq += (double)m * b.t.bpm / (60.0 * FS);
            i += m;
        }
        float d = 0.0f;
        for (size_t j = 0; j < l.size(); ++j) d = std::max(d, std::max(std::fabs(l[j] - a.L[j]), std::fabs(r[j] - a.R[j])));
        CHECK(d < 0.02f, "in place / odd blocks differ by %.4f", d);
        for (float fs2 : { 48000.0f, 96000.0f })
        {
            Run c(s, fs2);
            const tsig::Stereo y = tsig::loop(fs2, 90.0, 8);
            Sig ol(y.l.size()), orr(y.l.size());
            for (size_t j = 0; j < y.l.size(); j += B)
            {
                const int m = (int)std::min((size_t)B, y.l.size() - j);
                c.e->set(s);
                c.e->process(y.l.data() + j, y.r.data() + j, ol.data() + j, orr.data() + j, m, c.t.at());
                c.t.ppq += (double)m * 90.0 / (60.0 * fs2);
            }
            c.L = ol; c.R = orr;
            CHECK(c.finite() && c.rmsLR(0, (int)ol.size()) > 1e-3f, "fs %.0f not finite or silent", fs2);
        }
        std::printf("buffers: in place and odd block sizes match; 48 and 96 kHz run\n");
    }

    // ---- 9. level matching against bypass, and every factory program -------------------------------------------------
    {
        float lo = 99, hi = -99, pmax = 0;
        int n = 0;
        for (double bpm : { 90.0, 120.0 })
        {
            const tsig::Stereo x = tsig::loop(FS, bpm, 16);
            const float ref = std::sqrt(0.5f * (Run::rms(x.l, 0, (int)x.l.size()) * Run::rms(x.l, 0, (int)x.l.size()) + Run::rms(x.r, 0, (int)x.r.size()) * Run::rms(x.r, 0, (int)x.r.size())));
            {
                Settings s;
                Run r(s); r.t.bpm = bpm;
                r.feed(x.l, x.r, s);
                const float d = db(r.rmsLR(0, (int)x.l.size()) / ref);
                CHECK(d > -2.0f && d < 2.5f, "defaults at %.0f bpm: %+.1f dB", bpm, d);
            }
            for (const chp::ProgDef& p : chp::programs())
            {
                const std::vector<float> v = chp::programValues(p);
                const Settings s = chp::toSettings(v.data());
                Run r(s); r.t.bpm = bpm;
                r.feed(x.l, x.r, s);
                const float a = db(r.rmsLR(0, (int)x.l.size()) / ref), pk = r.peak();
                CHECK(r.finite(), "program %s not finite / over full scale", p.name);
                CHECK(a > -5.0f && a < 4.0f, "program %s at %.0f bpm: %+.1f dB", p.name, bpm, a);
                CHECK(pk < 0.9f, "program %s peak %.2f", p.name, pk);
                // not silent, and it really scratches: the output differs from the track
                double d = 0.0;
                for (size_t i = 0; i < x.l.size(); ++i) d += std::fabs(r.L[i] - x.l[i]);
                CHECK(d > 20.0, "program %s does not scratch", p.name);
                lo = std::min(lo, a); hi = std::max(hi, a); pmax = std::max(pmax, pk);
                if (bpm == 90.0) ++n;
            }
        }
        std::printf("programs: %d rendered at 90 and 120 bpm, %+.1f .. %+.1f dB against bypass, peak %.2f (loop peak 0.60)\n", n, lo, hi, pmax);
        CHECK(n >= 8 + 3 && n <= 24 + 6, "program count %d", n);
        CHECK(std::string(chp::programs()[0].name) == "Init", "program 0 is not Init");
        int bent = 0;
        for (const chp::ProgDef& p : chp::programs()) if (std::string(p.name).rfind("Bent: ", 0) == 0) ++bent;
        CHECK(bent >= 3 && bent <= 6, "%d Bent programs", bent);
    }

    // ---- 9b. regressions from the 2026-12-14 quality check -------------------------------------------------------
    {
        // a 440 Hz tone, SCRATCH off for the first 3 s (so there is a record to grab), then latched with the settings
        // `at(t)` gives block by block (t = seconds since the latch). Returns the whole output.
        const int PRE = (int)(3.0f * FS);
        auto latched = [&](const Settings& base, float secs, const std::function<Settings(float)>& at) {
            const int M = PRE + (int)(secs * FS);
            const Sig tone = sine(440.0f, 0.5f, M);
            Settings off = base; off.scratch = false;
            Run r(off);
            r.feed(Sig(tone.begin(), tone.begin() + PRE), off);
            Sig out = r.L;
            for (int i = PRE; i < M; i += B)
            {
                const Sig blk(tone.begin() + i, tone.begin() + std::min(M, i + B));
                r.feed(blk, at((float)(i - PRE) / FS));
                out.insert(out.end(), r.L.begin(), r.L.end());
            }
            return out;
        };
        auto latchedSet = [&](int pattern) { Settings s = bare(pattern); s.fill = 0; s.scratch = true; s.quantize = 0; return s; };
        // a knob turned mid-scratch never jumps the record (REACH and SWING glide): turned fast (REACH +30 / s, SWING
        // +10 / s) the high-frequency burst is no worse than the same scratch with the knob already at the end value
        // (the record used to jump at every block: +24 dB for REACH, +26 dB for SWING)
        for (int knob = 0; knob < 2; ++knob)
        {
            Settings lo = latchedSet(0); lo.reach = 60.0f; lo.swing = 0.0f;
            Settings hi = lo;
            if (knob == 0) hi.reach = 90.0f; else hi.swing = 10.0f;
            const Sig still = latched(hi, 3.0f, [&](float) { return hi; });
            const Sig moved = latched(lo, 3.0f, [&](float t) {
                Settings s = lo; const float k = std::min(1.0f, t / 1.0f);          // a one-second turn
                s.reach = lo.reach + (hi.reach - lo.reach) * k; s.swing = lo.swing + (hi.swing - lo.swing) * k;
                return s; });
            const float cs = clickDb(still, PRE + (int)(0.2f * FS), PRE + (int)(1.2f * FS), 0.5f);
            const float cx = clickDb(moved, PRE + (int)(0.2f * FS), PRE + (int)(1.2f * FS), 0.5f);
            CHECK(cx < cs + 6.0f, "%s turned while scratching: %.1f dB above 8 kHz (the same scratch, knob already there: %.1f)",
                  knob ? "SWING" : "REACH", cx, cs);
        }
        // SCRATCH already on when the plugin loads: the record is empty for the first moments, yet the scratch must
        // come in once there is something to scratch (was dead for good, the beat ducked under nothing)
        {
            Settings s = latchedSet(15); s.beat = 85.0f;
            const int M = (int)(5.0f * FS);
            const Sig tone = sine(440.0f, 0.5f, M);
            Run r(s);
            r.feed(tone, s);
            double d = 0.0;
            const int from = (int)(2.0f * FS);
            for (int i = from; i < M; ++i) { const double e = (double)r.L[(size_t)i] - (double)tone[(size_t)i] * 0.7225; d += e * e; }
            CHECK(std::sqrt(d / (double)(M - from)) > 0.01, "SCRATCH on at load: the record stays silent");
        }
        // CUE near the end of the record: the hand keeps its room (no flattened strokes, no click beyond the same scratch
        // with the needle at the start of the record)
        {
            float lv[2], ck[2];
            for (int k = 0; k < 2; ++k)
            {
                Settings s = latchedSet(0); s.grab = 1; s.cue = k ? 127.0f : 0.0f; s.reach = 100.0f;
                const Sig out = latched(s, 4.0f, [&](float) { return s; });
                lv[k] = Run::rms(out, PRE + (int)(1.0f * FS), (int)out.size());
                ck[k] = clickDb(out, PRE + (int)(1.0f * FS), (int)out.size(), 0.5f);
            }
            CHECK(lv[1] > 0.6f * lv[0], "CUE 127: the scratch has gone quiet (%.3f against %.3f)", lv[1], lv[0]);
            CHECK(ck[1] < ck[0] + 6.0f, "CUE 127: a click at the end of the record (%.1f dB against %.1f)", ck[1], ck[0]);
        }
        // BENT SKIP stays near the grabbed beat: after 25 s of skipping the scratch still moves the record
        {
            Settings s = latchedSet(0); s.bend = true; s.bSkip = 127.0f;
            const Sig out = latched(s, 26.0f, [&](float) { return s; });
            const int n = (int)out.size();
            const float early = Run::rms(out, PRE + (int)(0.3f * FS), PRE + (int)(1.3f * FS));
            const float late = Run::rms(out, n - (int)(6.0f * FS), n);
            CHECK(std::fabs(late - early) < 0.1f * early, "SKIP drifts: level %.3f late against %.3f early", late, early);
        }
    }

    // ---- 10. fuzz: random settings and transport every block, 25 s, sometimes hot input ----------------------------
    {
        Rng g(77);
        Settings s;
        Run r(s);
        const int n = (int)(25.0f * FS);
        Sig l(B), rr(B), ol(B), orr(B);
        bool ok = true;
        float pk = 0.0f;
        const tsig::Stereo x = tsig::loop(FS, 97.0, 8);
        for (int i = 0, blk = 0; i < n; i += B, ++blk)
        {
            if (blk % 40 == 0)
            {
                s.engage = g.uni() > 0.1f; s.level = 127 * g.uni(); s.grab = (int)(g.uni() * 4); s.cue = 127 * g.uni();
                s.hold = g.uni() > 0.7f; s.pattern = (int)(g.uni() * kNumPatterns); s.reach = 127 * g.uni();
                s.rate = (int)(g.uni() * 3); s.fill = (int)(g.uni() * kNumFills); s.beat = 127 * g.uni(); s.deck = 127 * g.uni();
                s.scratch = g.uni() > 0.5f; s.snap = g.uni() > 0.5f; s.pitch = 127 * g.uni(); s.speed = (int)(g.uni() * 3);
                s.feel = 127 * g.uni(); s.curve = (int)(g.uni() * 3); s.hamster = g.uni() > 0.7f; s.tone = 127 * g.uni();
                s.end = (int)(g.uni() * 3); s.quantize = (int)(g.uni() * 4); s.swing = 127 * g.uni(); s.width = 127 * g.uni();
                s.bend = g.uni() > 0.5f; s.bWow = 127 * g.uni(); s.bSkip = 127 * g.uni(); s.bDrag = 127 * g.uni();
                s.bGrit = 127 * g.uni(); s.bStatic = 127 * g.uni(); s.bBounce = 127 * g.uni(); s.bFlip = (int)(g.uni() * 3);
            }
            if (blk % 300 == 0) { r.t.playing = g.uni() > 0.2f; r.t.bpm = 40.0 + 200.0 * g.uni(); r.t.num = 2 + (int)(g.uni() * 6); }
            if (blk % 500 == 250) r.t.ppq = std::floor(r.t.ppq * g.uni());   // the MPC loops back
            if (blk % 997 == 0) { r.e->reset(); }
            const float hot = (blk / 200) % 3 == 2 ? 3.0f : 1.0f;
            for (int k = 0; k < B; ++k)
            {
                const size_t j = (size_t)((i + k) % (int)x.l.size());
                l[(size_t)k] = x.l[j] * hot; rr[(size_t)k] = x.r[j] * hot;
            }
            r.e->set(s);
            r.e->process(l.data(), rr.data(), ol.data(), orr.data(), B, r.t.at());
            r.t.ppq += (double)B * r.t.bpm / (60.0 * FS);
            for (int k = 0; k < B; ++k)
            {
                if (!std::isfinite(ol[(size_t)k]) || !std::isfinite(orr[(size_t)k])) ok = false;
                pk = std::max(pk, std::max(std::fabs(ol[(size_t)k]), std::fabs(orr[(size_t)k])));
            }
        }
        CHECK(ok, "fuzz: not finite");
        CHECK(pk < 12.0f, "fuzz: peak %.1f", pk);
        std::printf("fuzz: 25 s of random settings, tempos and loop jumps, finite, peak %.2f (input up to 1.8)\n", pk);
    }

    // ---- 11. CPU ----------------------------------------------------------------------------------------------------
    {
        Settings s; s.pattern = 15; s.scratch = true; s.fill = 0; s.bend = true; s.bWow = 60; s.bSkip = 40; s.bGrit = 40;
        s.bStatic = 40; s.bBounce = 40; s.tone = 30;
        Run r(s);
        const tsig::Stereo x = tsig::loop(FS, 90.0, 16);
        const int reps = 3;
        auto t0 = std::chrono::steady_clock::now();
        for (int k = 0; k < reps; ++k) r.feed(x.l, x.r, s);
        auto t1 = std::chrono::steady_clock::now();
        const double secs = std::chrono::duration<double>(t1 - t0).count();
        const double audio = reps * (double)x.l.size() / FS;
        std::printf("cpu: %.2f %% of one core on this machine, scratching all the time with every bend up (%.1f x real time)\n",
                    100.0 * secs / audio, audio / secs);
    }

    std::printf(fails ? "\n%d FAILED\n" : "\nall tests passed\n", fails);
    return fails ? 1 : 0;
}
