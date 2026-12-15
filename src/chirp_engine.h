// chirp_engine.h - the Chirpz DSP: a record deck that listens to the track, a hand that scratches it in time, and a
// two-channel mixer with a crossfader. No allocation, no locks and no host calls in process().
//
// SPDX-License-Identifier: MIT
//
// Signal flow
//   input ──┬──────────────────────────────── × BEAT (only while scratching) ──┐
//           │                                                                  ├─ × LEVEL ─ out   (BYPASS: input, exact)
//           └─ the RECORD (ring, always listening) ─ hand ─ fader ─ TONE ─ WIDTH ─ × DECK ──┘
//
// The record. The input is written, all the time, into a stereo ring (about 12 s at 44.1 kHz) with three half-band
// decimated copies (1/2, 1/4, 1/8 rate). When a scratch starts, the last GRAB of audio (1/8 note .. a bar, in time
// with the MPC) goes on the deck: CUE picks where in it the needle sits, and SNAP moves the needle to just before the
// first hit after the cue. The ring keeps recording the track underneath (so the next grab has no gap in it) and only
// stops when a scratch runs so long it would record over the record in use. HOLD stops it: the record stays put.
// Reads use 4-point Hermite interpolation and pick the copy that suits the record's speed (a record pushed at 3x is
// read from the 1/4-rate copy, blended between copies), so fast flicks do not alias the way plain resampling does.
//
// The hand. chirp_patterns.h holds the patterns on a 48-per-quarter grid; the pattern clock is the MPC's song
// position (ppq) when it plays, else a free clock at the MPC's tempo. A stroke is a half-cosine from wherever the
// record is to the target (REACH sets the full travel, 25 ms .. 600 ms of audio). A release hands the record back to
// the platter, which keeps spinning under the slipmat: the mat's friction drags the record up to speed in about
// 0.12 s (our figure, docs/DESIGN.md; the 0.7 s a DJ deck takes from standstill is its motor starting, not a release).
// A record at rest makes no sound: a phono cartridge senses groove velocity, so the output fades in over the first
// 0.35x of speed (smoothed over 1 ms, so a record caught dead never clicks). That also keeps a held record from
// parking a DC step under the fader.
//
// The fader. Every cut is a smoothstep ramp (CURVE: 0.6 / 2 / 7 ms), so a cut never clicks. HAMSTER reverses it.
//
// When. FILL plays the pattern in the last beat(s) or bar of every N bars; the SCRATCH footswitch starts it at the next
// QUANTIZE step and holds it on. END shapes how a fill finishes: a fader cut, a release that rides into the downbeat,
// or a backspin.
//
// BENT (all inert while Bend is down, bit for bit): WOW (the clock wobbles: pitch wow on the record), SKIP (address
// lines jump: the needle skips grooves), DRAG (the platter filter sluggish: strokes lag and the motor is weak), GRIT
// (RAM words trimmed: bits and rate drop on the record), STATIC (a hand on the preamp: crackle that follows the
// record's speed), BOUNCE (the fader's contacts chatter at every cut), FLIP (Stock / Reverse / Ping-Pong).

#pragma once

#include "chirp_patterns.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>

namespace chz {

constexpr float kPi = 3.14159265358979f;

struct Rng
{
    uint32_t s;
    explicit Rng(uint32_t seed = 1u) : s(seed ? seed : 1u) {}
    uint32_t next() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return s; }
    float uni() { return (float)(next() >> 8) * (1.0f / 16777216.0f); }
    float bi() { return uni() * 2.0f - 1.0f; }
};

// ---- parameter laws (shared with the plugin's display text and the tests) --------------------------------------
inline float sq100(float v) { const float x = std::max(0.0f, v) / 100.0f; return x * x; }   // 100 = unity, 127 = +4.2 dB
inline float outGain(float v) { return sq100(v); }
inline float beatGain(float v) { return sq100(v); }
inline float deckGain(float v) { return sq100(v); }
inline float reachSeconds(float v) { return 0.025f * std::pow(24.0f, std::clamp(v, 0.0f, 127.0f) / 127.0f); }
inline float pitchShare(float v) { return std::clamp((v - 64.0f) / 63.0f, -1.0f, 1.0f) * 0.08f; }       // +-8 %
inline float speedRatio(int i) { static const float r[3] = { 1.0f, 45.0f / (100.0f / 3.0f), 78.0f / (100.0f / 3.0f) }; return r[std::clamp(i, 0, 2)]; }
inline float swingShare(float v) { return 0.5f + 0.25f * std::clamp(v, 0.0f, 127.0f) / 127.0f; }       // 50 .. 75 %
inline float curveMs(int i) { static const float m[3] = { 0.6f, 2.0f, 7.0f }; return m[std::clamp(i, 0, 2)]; }
inline float rateMul(int i) { static const float m[3] = { 2.0f, 1.0f, 0.5f }; return m[std::clamp(i, 0, 2)]; }   // Half, Normal, Double
inline float quantizeQ(int i) { static const float q[4] = { 0.25f, 0.5f, 1.0f, -1.0f }; return q[std::clamp(i, 0, 3)]; }   // -1 = bar
constexpr int kNumGrabs = 4;      // 1/8, Beat, Half Bar, Bar
constexpr int kNumFills = 10;
struct FillDef { int beats; int bars; };   // beats < 0 = a whole bar; beats == 0 = off
inline FillDef fillDef(int i)
{
    static const FillDef f[kNumFills] = { { 0, 1 }, { 1, 4 }, { 2, 4 }, { -1, 4 }, { 1, 2 }, { 2, 2 }, { -1, 2 }, { 1, 1 },
                                          { 2, 1 }, { -1, 8 } };
    return f[std::clamp(i, 0, kNumFills - 1)];
}
inline const char* fillName(int i)
{
    static const char* const n[kNumFills] = { "Off", "Beat / 4 Bars", "2 Beats / 4 Bars", "Bar / 4 Bars", "Beat / 2 Bars",
                                              "2 Beats / 2 Bars", "Bar / 2 Bars", "Beat / Bar", "2 Beats / Bar", "Bar / 8 Bars" };
    return n[std::clamp(i, 0, kNumFills - 1)];
}

struct Settings
{
    bool engage = true;
    float level = 100.0f;
    int grab = 1;
    float cue = 0.0f;
    bool hold = false;
    int pattern = 3;
    float reach = 80.0f;
    int rate = 1;
    int fill = 2;
    float beat = 80.0f;
    float deck = 100.0f;
    bool scratch = false;
    bool snap = true;
    float pitch = 64.0f;
    int speed = 0;
    float feel = 16.0f;
    int curve = 1;
    bool hamster = false;
    float tone = 64.0f;
    int end = 0;          // 0 Cut, 1 Ride, 2 Spin
    int quantize = 2;
    float swing = 0.0f;
    float width = 127.0f;
    // BENT
    bool bend = false;
    float bWow = 0, bSkip = 0, bDrag = 0, bGrit = 0, bStatic = 0, bBounce = 0;
    int bFlip = 0;
};

// The MPC's transport for one block (the plugin fills it from ProcessContext).
struct Clock
{
    bool running = false;      // playing, with a valid tempo and song position
    double ppq = 0.0;          // song position at the block's first sample, quarter notes
    double barStartPpq = 0.0;
    double bpm = 90.0;
    bool tempoValid = false;
    int num = 4, den = 4;
};

class Engine
{
public:
    static constexpr int kLevels = 4;
    static constexpr int kBits0 = 19;                       // 2^19 samples at full rate: 11.9 s at 44.1 kHz
    static constexpr int kHalfTaps = 10;                    // half-band FIR, 39 taps (Kaiser, beta 7)
    static constexpr int kHbDelay = 19;

    Engine()
    {
        for (int l = 0; l < kLevels; ++l)
        {
            size_[l] = (int64_t)1 << (kBits0 - l);
            ring_[l][0].assign((size_t)size_[l], 0.0f);
            ring_[l][1].assign((size_t)size_[l], 0.0f);
        }
        patterns_ = buildPatterns();
        prepare(44100.0f);
        reset();
    }

    void prepare(float fs)
    {
        fs_ = fs > 1000.0f ? fs : 44100.0f;
        smooth_ = 1.0f - std::exp(-1.0f / (0.010f * fs_));
        beatStep_ = 1.0f / (0.006f * fs_);
        engageStep_ = 1.0f / (0.005f * fs_);
        vgK_ = 1.0f - std::exp(-1.0f / (0.001f * fs_));
        throwK_ = 1.0f - std::exp(-1.0f / (0.006f * fs_));
        reachK_ = 1.0f - std::exp(-1.0f / (0.030f * fs_));   // REACH and SWING glide over ~30 ms (a knob turned mid-scratch never jumps the record)
        guard_ = 192;   // the 1/8-rate copy lags the newest sample by 133 samples, plus interpolation
    }

    void reset()
    {
        oldest_ = w_[0];   // what was written before a reset is never read (no 8 MB clear on the audio thread)
        sess_ = Session{};
        gateLin_ = 0.0f; gateTarget_ = 0.0f;
        beatCur_ = 1.0f; engageCur_ = set_.engage ? 1.0f : 0.0f;
        levelCur_ = outGain(set_.level); deckCur_ = deckGain(set_.deck);
        clockInit_ = false; freePpq_ = 0.0; wasHost_ = false;
        latchPrev_ = false; latchOn_ = false; armed_ = false;
        lpL_ = lpR_ = hpL_ = hpR_ = hpxL_ = hpxR_ = 0.0f;
        feelRng_ = Rng(0x1234567u); bentRng_ = Rng(0xC41295u);
        clearBent();
        frozenByHold_ = false;
        smInit_ = false;
    }

    void set(const Settings& s) { set_ = s; }
    const Settings& settings() const { return set_; }

    float sampleRate() const { return fs_; }
    bool scratching() const { return sess_.active || gateLin_ > 0.0f; }
    int64_t written() const { return w_[0]; }

    void process(const float* inL, const float* inR, float* outL, float* outR, int n, const Clock& clk)
    {
        const Settings& s = set_;
        // ---- block constants ----------------------------------------------------------------------------------
        const double bpm = std::clamp(clk.tempoValid ? clk.bpm : (clockInit_ ? lastBpm_ : 90.0), 20.0, 400.0);
        lastBpm_ = bpm;
        const double dq = bpm / (60.0 * (double)fs_);           // quarter notes per sample
        const int num = std::clamp(clk.num, 1, 32), den = (clk.den == 2 || clk.den == 8 || clk.den == 16) ? clk.den : 4;
        const double beatQ = 4.0 / den, barQ = num * beatQ;
        double ppq;
        double barRef = 0.0;
        int64_t barRefNum = 0;
        if (clk.running)
        {
            ppq = clk.ppq;
            barRef = clk.barStartPpq;
            barRefNum = (int64_t)std::llround(clk.barStartPpq / barQ);
            const bool jumped = !wasHost_ || std::fabs(ppq - expectPpq_) > 0.05;
            if (jumped && sess_.active) endSession();
            if (jumped) armed_ = false;
        }
        else
        {
            if (wasHost_ || !clockInit_) { freePpq_ = clockInit_ ? std::ceil(lastPpq_) : 0.0; if (sess_.active) endSession(); }
            ppq = freePpq_;
        }
        wasHost_ = clk.running;
        clockInit_ = true;

        const float lvlT = outGain(s.level), deckT = deckGain(s.deck), beatT = beatGain(s.beat);
        const float rs = reachSeconds(s.reach) * fs_;
        const float motor = speedRatio(s.speed) * (1.0f + pitchShare(s.pitch));
        const float curveStep = 1.0f / std::max(1.0f, curveMs(s.curve) * 0.001f * fs_);
        const float feel = std::clamp(s.feel, 0.0f, 127.0f) / 127.0f;
        const float swing = swingShare(s.swing);
        const float width = std::clamp(s.width, 0.0f, 127.0f) / 127.0f;
        const FillDef fd = fillDef(s.fill);
        const double fillQ = fd.beats == 0 ? 0.0 : (fd.beats < 0 ? barQ : std::min(barQ, fd.beats * beatQ));
        const bool bent = s.bend;
        const float bDrag = bent ? s.bDrag / 127.0f : 0.0f;
        const float accel = 1.0f / (0.12f * (1.0f + 4.0f * bDrag)) / fs_;     // slipmat friction: 0.12 s to full speed
        setTone(s.tone);

        if (!smInit_) { rsCur_ = rs; swingCur_ = swing; smInit_ = true; }
        // HOLD: the record stays on the deck between scratches (once there is something on it)
        frozenByHold_ = s.hold && (w_[0] - oldest_) > (int64_t)fs_;
        // SCRATCH footswitch: latch at the next QUANTIZE step
        if (s.scratch && !latchPrev_ && s.engage)
        {
            const float q = quantizeQ(s.quantize);
            armed_ = true;
            if (q > 0.0f) armAt_ = std::ceil(ppq / q - 1e-9) * q;
            else
            {
                const double rel = ppq - barRef;
                armAt_ = barRef + std::ceil(rel / barQ - 1e-9) * barQ;
            }
        }
        if (!s.scratch || !s.engage) { armed_ = false; latchOn_ = false; }
        latchPrev_ = s.scratch;
        if (s.pattern != sess_.pendingPattern) sess_.pendingPattern = std::clamp(s.pattern, 0, kNumPatterns - 1);
        if (sess_.active && s.rate != sess_.rate)
        {   // keep the pattern position across a RATE change
            const double u = (ppq - sess_.ppqStart) * kUnitsPerQuarter / rateMul(sess_.rate);
            sess_.ppqStart = ppq - u * rateMul(s.rate) / kUnitsPerQuarter;
            sess_.rate = s.rate;
        }

        for (int i = 0; i < n; ++i)
        {
            const float xl = inL[i], xr = inR[i];
            rsCur_ += (rs - rsCur_) * reachK_;
            swingCur_ += (swing - swingCur_) * reachK_;
            // the ring keeps listening while the hand scratches (so the next grab is the track as it played), unless
            // HOLD keeps the record, or a long scratch would start to record over the part of the record in use
            if (!frozenByHold_)
            {
                if (!sess_.active || sess_.empty) write(xl, xr);
                else if (w_[0] - size_[0] + guard_ < (int64_t)sess_.cue - (int64_t)(0.5f * fs_))
                {
                    write(xl, xr);
                    sess_.lo = std::max(sess_.lo, (double)(w_[0] - size_[0] + guard_) - sess_.cue);
                }
            }

            // ---- when: fills and the footswitch ----------------------------------------------------------------
            bool inFill = false;
            double fillStart = 0.0, fillEnd = 0.0;
            if (fillQ > 0.0 && s.engage)
            {
                const double k = std::floor((ppq - barRef) / barQ + 1e-9);
                const double barStart = barRef + k * barQ;
                const int64_t barNum = barRefNum + (int64_t)k;
                const int64_t m = ((barNum % fd.bars) + fd.bars) % fd.bars;
                if (m == fd.bars - 1)
                {
                    fillStart = barStart + barQ - fillQ;
                    fillEnd = barStart + barQ;
                    inFill = ppq >= fillStart - 1e-9 && ppq < fillEnd - 1e-9;
                }
            }
            if (armed_ && ppq >= armAt_ - 1e-9) { armed_ = false; latchOn_ = true; latchStart_ = armAt_; }
            // a scratch that began before anything was recorded (SCRATCH already on at a load): start it again as soon as
            // there is something on the record, from the same place in the pattern
            if (sess_.active && sess_.empty && (w_[0] - oldest_) > (int64_t)(0.1f * fs_)) endSession();
            const bool want = inFill || latchOn_;
            if (want && !sess_.active) startSession(inFill && !latchOn_ ? fillStart : (latchOn_ ? latchStart_ : fillStart), s, bpm, beatQ, barQ);
            if (sess_.active)
            {
                if (!want) endSession();
                else
                {
                    sess_.endless = latchOn_;
                    if (inFill) sess_.endPpq = fillEnd;
                }
            }

            // ---- the scratch -----------------------------------------------------------------------------------
            float sl = 0.0f, sr = 0.0f;
            const bool live = sess_.active || gateLin_ > 0.0f;
            if (live)
            {
                float target = 0.0f;
                if (sess_.active)
                {
                    const bool ending = !sess_.endless && s.end > 0 && ppq >= sess_.endPpq - 0.5 * beatQ;
                    target = hand(ppq, rsCur_, motor, accel, feel, swingCur_, ending ? s.end : 0) ? 1.0f : 0.0f;
                    if (!ending && s.hamster) target = 1.0f - target;
                }
                updateGate(target, curveStep, bent, s);
                readScratch(sl, sr, s, bent);   // also while the fader is shut, so the needle's speed stays true
                const float g = gateLin_ * gateLin_ * (3.0f - 2.0f * gateLin_);
                deckCur_ += (deckT - deckCur_) * smooth_;
                sl *= g * deckCur_; sr *= g * deckCur_;
                // TONE, WIDTH
                toneProcess(sl, sr);
                const float mid = 0.5f * (sl + sr), side = 0.5f * (sl - sr) * width;
                sl = mid + side; sr = mid - side;
                if (bent && s.bFlip == 2)
                {
                    panCur_ += (sess_.panTarget - panCur_) * smooth_;
                    const float a = (panCur_ + 1.0f) * 0.25f * kPi;
                    const float m2 = mid * 1.41421356f;
                    sl = m2 * std::cos(a); sr = m2 * std::sin(a);
                }
            }

            // ---- the mixer ---------------------------------------------------------------------------------------
            const float beatTarget = live ? beatT : 1.0f;
            if (beatCur_ != beatTarget)
            {
                if (std::fabs(beatTarget - beatCur_) <= beatStep_) beatCur_ = beatTarget;
                else beatCur_ += beatCur_ < beatTarget ? beatStep_ : -beatStep_;
            }
            if (levelCur_ != lvlT) { levelCur_ += (lvlT - levelCur_) * smooth_; if (std::fabs(lvlT - levelCur_) < 1e-6f) levelCur_ = lvlT; }
            float wl, wr;
            if (beatCur_ == 1.0f && !live) { wl = xl * levelCur_; wr = xr * levelCur_; }
            else { wl = (xl * beatCur_ + sl) * levelCur_; wr = (xr * beatCur_ + sr) * levelCur_; }
            // BYPASS: a 5 ms crossfade, then the input bit for bit
            const float eT = s.engage ? 1.0f : 0.0f;
            if (engageCur_ != eT)
            {
                if (std::fabs(eT - engageCur_) <= engageStep_) engageCur_ = eT;
                else engageCur_ += engageCur_ < eT ? engageStep_ : -engageStep_;
            }
            if (engageCur_ >= 1.0f) { outL[i] = wl; outR[i] = wr; }
            else if (engageCur_ <= 0.0f) { outL[i] = xl; outR[i] = xr; }
            else { outL[i] = xl + engageCur_ * (wl - xl); outR[i] = xr + engageCur_ * (wr - xr); }

            ppq += dq;
        }
        lastPpq_ = ppq;
        expectPpq_ = ppq;
        if (!clk.running) freePpq_ = ppq;
    }

private:
    // ---- the record: ring with half-band copies ----------------------------------------------------------------
    static float hb(const std::vector<float>& r, int64_t mask, int64_t c)
    {
        static const float h[kHalfTaps] = { 0.3154576780f, -0.0978235392f, 0.0506813148f, -0.0288698920f, 0.0163969097f,
                                            -0.0088434220f, 0.0043456130f, -0.0018405410f, 0.0006007120f, -0.0000993677f };
        float acc = 0.49998907f * r[(size_t)(c & mask)];
        for (int k = 0; k < kHalfTaps; ++k)
        {
            const int64_t o = 2 * k + 1;
            acc += h[k] * (r[(size_t)((c - o) & mask)] + r[(size_t)((c + o) & mask)]);
        }
        return acc;
    }

    void write(float l, float r)
    {
        const int64_t i0 = w_[0];
        ring_[0][0][(size_t)(i0 & (size_[0] - 1))] = l;
        ring_[0][1][(size_t)(i0 & (size_[0] - 1))] = r;
        w_[0] = i0 + 1;
        int64_t i = i0;
        for (int lv = 1; lv < kLevels; ++lv)
        {
            // a sample of level lv is centred on an even sample of level lv-1, kHbDelay behind the newest one
            if ((i & 1) == 0) break;
            const int64_t c = i - kHbDelay;
            if (c < 0) break;
            const int64_t j = c / 2;
            const int64_t mk = size_[lv - 1] - 1;
            ring_[lv][0][(size_t)(j & (size_[lv] - 1))] = hb(ring_[lv - 1][0], mk, c);
            ring_[lv][1][(size_t)(j & (size_[lv] - 1))] = hb(ring_[lv - 1][1], mk, c);
            w_[lv] = j + 1;
            i = j;
        }
    }

    static float herm(float xm1, float x0, float x1, float x2, float t)
    {
        const float c1 = 0.5f * (x1 - xm1);
        const float c2 = xm1 - 2.5f * x0 + 2.0f * x1 - 0.5f * x2;
        const float c3 = 0.5f * (x2 - xm1) + 1.5f * (x0 - x1);
        return ((c3 * t + c2) * t + c1) * t + x0;
    }

    void readLevel(int lv, double pos0, float& l, float& r) const
    {
        const double p = pos0 / (double)((int64_t)1 << lv);
        const double fl = std::floor(p);
        const float t = (float)(p - fl);
        const int64_t k = (int64_t)fl, m = size_[lv] - 1;
        const float* a = ring_[lv][0].data();
        const float* b = ring_[lv][1].data();
        const size_t i0 = (size_t)((k - 1) & m), i1 = (size_t)(k & m), i2 = (size_t)((k + 1) & m), i3 = (size_t)((k + 2) & m);
        l = herm(a[i0], a[i1], a[i2], a[i3], t);
        r = herm(b[i0], b[i1], b[i2], b[i3], t);
    }

    void readAt(double pos, float speed, float& l, float& r) const
    {
        const float lvF = speed <= 1.0f ? 0.0f : std::min((float)(kLevels - 1), std::log2(speed));
        const int lv = (int)lvF;
        const float f = lvF - (float)lv;
        readLevel(lv, pos, l, r);
        if (f > 0.001f && lv + 1 < kLevels)
        {
            float l2, r2;
            readLevel(lv + 1, pos, l2, r2);
            l += f * (l2 - l); r += f * (r2 - r);
        }
    }

    // ---- the hand ----------------------------------------------------------------------------------------------
    struct Session
    {
        bool active = false, endless = false, ending = false, empty = false;
        double ppqStart = 0.0, endPpq = 0.0, cue = 0.0, uBase = 0.0;
        double lo = 0.0, hi = 0.0;          // valid read range, as offsets from the cue
        double x = 0.0, xStart = 0.0;       // the record's offset from the cue, samples
        double xLag = 0.0, prevRead = 0.0;
        double wowOff = 0.0, skipOff = 0.0, skipOld = 0.0;
        float v = 0.0f, pTarget = 0.0f, delay = 0.0f, hydro = 0.0f, spinV = 0.0f;
        int seg = -1, gateIdx = 0, pattern = 3, pendingPattern = 3, rate = 1;
        float lastU = -1.0f;
        float panTarget = 0.0f;
        int skipFade = 0;
        bool gate = true;
    };

    void startSession(double ppqStart, const Settings& s, double bpm, double beatQ, double barQ)
    {
        Session ns;
        ns.active = true;
        ns.pattern = ns.pendingPattern = std::clamp(s.pattern, 0, kNumPatterns - 1);
        ns.rate = s.rate;
        ns.ppqStart = ppqStart;
        ns.endPpq = ppqStart + 1e9;
        // the record: the last GRAB of the track
        static const double grabQ[kNumGrabs] = { 0.5, 1.0, -0.5, -1.0 };   // negative: share of a bar
        const int g = std::clamp(s.grab, 0, kNumGrabs - 1);
        const double q = grabQ[g] > 0.0 ? grabQ[g] * beatQ : -grabQ[g] * barQ;
        const int64_t newest = w_[0] - guard_;
        const int64_t oldest = std::max(oldest_, w_[0] - size_[0]) + guard_;
        const double avail = (double)(newest - oldest);
        if (avail < 0.05 * (double)fs_)
        {   // nothing on the record yet (just loaded or reset): the hand moves, the deck stays silent
            ns.empty = true;
            ns.cue = (double)w_[0];
            sess_ = ns;
            gateLin_ = 0.0f;
            clearBent();
            return;
        }
        double len = q * 60.0 / bpm * (double)fs_;
        len = std::clamp(len, 64.0, std::min(8.0 * (double)fs_, avail));
        double start = (double)newest - len;
        if (start < (double)oldest) start = (double)oldest;
        double cue = start + std::clamp(s.cue, 0.0f, 127.0f) / 127.0f * len;
        if (s.snap) cue = snapToHit(cue, std::min(0.08 * (double)fs_, (double)newest - cue));
        {   // leave room for the hand to reach forward (REACH, +30 % for FEEL and the longest stroke), or its stroke would
            // be flattened against the end of the record
            const double room = 1.3 * (double)reachSeconds(s.reach) * (double)fs_;
            cue = std::max((double)oldest, std::min(cue, (double)newest - room));
        }
        ns.cue = cue;
        ns.lo = (double)oldest - cue;
        ns.hi = (double)newest - cue;
        ns.prevRead = cue;
        ns.gate = patterns_[(size_t)ns.pattern].gate0;
        ns.panTarget = -0.7f;
        sess_ = ns;
        gateLin_ = 0.0f;
        vgCur_ = 0.0f; spdCur_ = 0.0f;
        clearBent();
    }

    void endSession() { sess_.active = false; }

    // The needle: the first hit within `win` samples after `c` (energy rise in 64-sample frames), less 1.5 ms.
    double snapToHit(double c, double win) const
    {
        const int frames = std::min(64, (int)(win / 64.0));
        if (frames < 3) return c;
        const int64_t base = (int64_t)std::floor(c);
        auto energy = [&](int64_t at) {
            float e = 0.0f;
            for (int k = 0; k < 64; ++k)
            {
                const size_t idx = (size_t)((at + k) & (size_[0] - 1));
                e += ring_[0][0][idx] * ring_[0][0][idx] + ring_[0][1][idx] * ring_[0][1][idx];
            }
            return e;
        };
        float prev = energy(base - 64), best = 0.0f, peak = 0.0f;
        int bestK = -1;
        for (int k = 0; k < frames; ++k)
        {
            const float e = energy(base + 64 * k);
            peak = std::max(peak, e);
            if (e - prev > best) { best = e - prev; bestK = k; }
            prev = e;
        }
        if (bestK < 0 || best < 1e-5f || best < 0.25f * peak) return c;
        // the first sample in the frame before and the rising frame that reaches a quarter of the rising frame's peak
        float pk = 0.0f;
        for (int k = 0; k < 64; ++k)
        {
            const size_t idx = (size_t)((base + 64 * bestK + k) & (size_[0] - 1));
            pk = std::max(pk, std::max(std::fabs(ring_[0][0][idx]), std::fabs(ring_[0][1][idx])));
        }
        int64_t hit = base + 64 * bestK;
        for (int64_t at = base + 64 * (bestK - 1); at < base + 64 * (bestK + 1); ++at)
        {
            const size_t idx = (size_t)(at & (size_[0] - 1));
            if (std::max(std::fabs(ring_[0][0][idx]), std::fabs(ring_[0][1][idx])) >= 0.25f * pk) { hit = at; break; }
        }
        return std::max(c, (double)hit - 0.0015 * (double)fs_);
    }

    // Moves the record for this sample; returns the pattern's fader (true = open).
    bool hand(double ppq, float rs, float motor, float accel, float feel, float swing, int endMode)
    {
        Session& se = sess_;
        if (endMode > 0)
        {
            if (!se.ending)
            {
                se.ending = true;
                se.xStart = se.x;
                se.seg = -2;
                se.spinV = -4.0f * motor;
                if (endMode != 2) se.v = std::max(0.0f, se.v);
                se.panTarget = -se.panTarget;
            }
            if (endMode == 2)
            {   // the backspin: the hand throws the record back (it gets there in a few ms, not at once), and it
                // slows as the platter drags against it
                const double left = std::max(1e-6, se.endPpq - ppq);
                const float slow = (float)std::min(1.0, 1.0 / (left * 60.0 / lastBpm_ * (double)fs_));
                se.spinV += (-0.4f * motor - se.spinV) * slow;
                se.v += (se.spinV - se.v) * throwK_;
            }
            else se.v += std::clamp(motor - se.v, -accel, accel);
            se.x += se.v;
            clampX();
            return true;
        }
        const Pattern* pat = &patterns_[(size_t)se.pattern];
        double u = (ppq - se.ppqStart) * kUnitsPerQuarter / rateMul(se.rate);
        if (u < 0.0) u = 0.0;
        if (swing > 0.5001f)
        {
            const double eighth = 24.0, base = std::floor(u / eighth) * eighth, r = (u - base) / eighth;
            u = base + eighth * (r < swing ? 0.5 * r / swing : 0.5 + 0.5 * (r - swing) / (1.0 - swing));
        }
        float lu = (float)std::fmod(u - se.uBase, (double)pat->len);
        if (lu < se.lastU)
        {   // the pattern looped: take a new PATTERN now, from its start
            if (se.pendingPattern != se.pattern)
            {
                se.pattern = se.pendingPattern;
                pat = &patterns_[(size_t)se.pattern];
                se.uBase = u - (double)lu;
                lu = (float)std::fmod(u - se.uBase, (double)pat->len);
            }
            se.seg = -1; se.gateIdx = 0;
        }
        se.lastU = lu;
        // the segment
        int sg = se.seg < 0 ? 0 : se.seg;
        while (sg + 1 < (int)pat->segs.size() && lu >= pat->segs[(size_t)sg].u1) ++sg;
        const Seg& seg = pat->segs[(size_t)sg];
        if (sg != se.seg)
        {
            se.seg = sg;
            se.xStart = se.x;
            se.delay = feel * std::min(1.0f, 0.15f * (seg.u1 - seg.u0)) * feelRng_.uni();
            const float jit = 1.0f + feel * 0.18f * feelRng_.bi();
            se.pTarget = seg.p * jit + feel * 0.03f * feelRng_.bi();
            if (seg.kind == kHydro) { se.v = std::max(se.v, 0.5f * motor); se.hydro = 0.0f; }
            se.panTarget = -se.panTarget;
        }
        const float span = std::max(0.25f, seg.u1 - seg.u0 - se.delay);
        const float fr = std::clamp((lu - seg.u0 - se.delay) / span, 0.0f, 1.0f);
        const double xPrev = se.x;
        switch (seg.kind)
        {
            case kHand:
            {
                const float sh = 0.5f - 0.5f * std::cos(kPi * fr);
                se.x = se.xStart + ((double)se.pTarget * rs - se.xStart) * sh;
                break;
            }
            case kLin: se.x = se.xStart + ((double)se.pTarget * rs - se.xStart) * fr; break;
            case kHold: break;
            case kRelease:
                se.v += std::clamp(motor - se.v, -accel, accel);
                se.x += se.v;
                break;
            case kHydro:
            {
                se.v += std::clamp(motor - se.v, -accel, accel);
                se.hydro += 30.0f / fs_;
                if (se.hydro >= 1.0f) se.hydro -= 1.0f;
                const float rub = 1.0f - 0.45f * (0.5f + 0.5f * std::cos(2.0f * kPi * se.hydro));
                se.x += se.v * rub;
                break;
            }
            default: break;
        }
        if (seg.kind == kHand || seg.kind == kLin || seg.kind == kHold) se.v = (float)(se.x - xPrev);
        clampX();
        // the fader
        while (se.gateIdx < (int)pat->gates.size() && lu >= pat->gates[(size_t)se.gateIdx].u)
            se.gate = pat->gates[(size_t)se.gateIdx++].open;
        if (se.gateIdx == 0) se.gate = pat->gate0;
        return se.gate;
    }

    void clampX()
    {
        Session& se = sess_;
        if (se.x < se.lo) { se.x = se.lo; se.v = 0.0f; }
        if (se.x > se.hi) { se.x = se.hi; se.v = 0.0f; }
    }

    // ---- the fader -----------------------------------------------------------------------------------------------
    void updateGate(float target, float step, bool bent, const Settings& s)
    {
        if (bent && s.bBounce > 0.0f)
        {   // BOUNCE: the contacts chatter after every cut
            if (target != bounceLast_)
            {
                bounceLast_ = target;
                bounceLeft_ = 2 * (1 + (int)(s.bBounce / 127.0f * 3.99f));
                bounceTimer_ = (int)((0.0006f + 0.002f * bentRng_.uni()) * fs_);
            }
            if (bounceLeft_ > 0)
            {
                if (--bounceTimer_ <= 0)
                {
                    --bounceLeft_;
                    bounceTimer_ = (int)((0.0005f + 0.0025f * bentRng_.uni()) * fs_);
                }
                if (bounceLeft_ & 1) target = 1.0f - target;
                step = std::max(step, 1.0f / (0.0003f * fs_));
            }
        }
        gateTarget_ = target;
        if (gateLin_ < target) gateLin_ = std::min(target, gateLin_ + step);
        else if (gateLin_ > target) gateLin_ = std::max(target, gateLin_ - step);
        if (!sess_.active && gateLin_ <= 0.0f) { gateLin_ = 0.0f; sess_.ending = false; }
    }

    // ---- reading the record --------------------------------------------------------------------------------------
    void readScratch(float& l, float& r, const Settings& s, bool bent)
    {
        Session& se = sess_;
        if (se.empty) { l = r = 0.0f; return; }
        // DRAG: the platter lags the hand
        if (bent && s.bDrag > 0.0f)
        {
            const float tau = 0.0005f + 0.025f * s.bDrag / 127.0f;
            se.xLag += (se.x - se.xLag) * (double)(1.0f - std::exp(-1.0f / (tau * fs_)));
        }
        else se.xLag = se.x;
        if (!bentWas_) wowXPrev_ = se.x;
        bentWas_ = bent;
        if (bent)
        {
            // WOW: the clock wobbles, so the record's speed does
            if (s.bWow > 0.0f)
            {
                wowPh_ += 0.55f / fs_; if (wowPh_ >= 1.0f) wowPh_ -= 1.0f;
                wowPh2_ += 1.7f / fs_; if (wowPh2_ >= 1.0f) wowPh2_ -= 1.0f;
                const float m = 0.7f * std::sin(2.0f * kPi * wowPh_) + 0.3f * std::sin(2.0f * kPi * wowPh2_);
                const double step = se.x - wowXPrev_;
                se.wowOff += step * (double)(0.12f * s.bWow / 127.0f * m);
            }
            // SKIP: the needle jumps grooves (mostly back: a stuck groove), only while the record moves
            if (s.bSkip > 0.0f && std::fabs(se.v) > 0.2f)
            {
                const float k = s.bSkip / 127.0f;
                if (bentRng_.uni() < k * k * 8.0f / fs_)
                {
                    se.skipOld = se.skipOff;
                    const float jump = (0.015f + 0.06f * bentRng_.uni()) * fs_ * (bentRng_.uni() < 0.8f ? -1.0f : 1.0f);
                    double ns = se.skipOff + (double)jump;      // stay near the grabbed beat and inside the record
                    if (std::fabs(ns) > 0.12 * (double)fs_ || se.x + ns < se.lo || se.x + ns > se.hi) ns = se.skipOff - (double)jump;
                    se.skipOff = ns;
                    se.skipFade = (int)(0.003f * fs_);
                    skipFadeLen_ = se.skipFade;
                }
            }
            wowXPrev_ = se.x;
        }
        const double off = bent ? se.xLag + se.wowOff + se.skipOff : se.x;
        const bool rev = bent && s.bFlip == 1;                  // REVERSE: the hand's travel read backwards
        const double flipAt = (double)rsCur_;
        auto place = [&](double o) { return se.cue + std::clamp(rev ? flipAt - o : o, se.lo, se.hi); };
        const double pos = place(off);
        const double noSkip = place(off - se.skipOff);          // the speed is the record's, not the skip's jump
        const float speed = (float)std::fabs(noSkip - se.prevRead);
        se.prevRead = noSkip;
        spdCur_ += (speed - spdCur_) * vgK_;            // the copy that suits the speed, changed over ~1 ms
        readAt(pos, spdCur_, l, r);
        if (se.skipFade > 0)
        {   // the jump, crossfaded over 3 ms
            float ol, orr;
            const double old = place(off - se.skipOff + se.skipOld);
            readAt(old, spdCur_, ol, orr);
            const float t = (float)se.skipFade / (float)std::max(1, skipFadeLen_);
            l += t * (ol - l); r += t * (orr - r);
            --se.skipFade;
        }
        // a record at rest is silent: the cartridge reads groove velocity
        const float tv = std::min(1.0f, speed / 0.35f);
        vgCur_ += (tv * tv * (3.0f - 2.0f * tv) - vgCur_) * vgK_;   // ~1 ms: a record caught dead still never clicks
        l *= vgCur_; r *= vgCur_;
        if (bent)
        {
            // GRIT: fewer bits, lower rate
            if (s.bGrit > 0.0f)
            {
                const float k = s.bGrit / 127.0f;
                const int hold = 1 + (int)(k * 5.0f);
                if (++gritCount_ >= hold) { gritCount_ = 0; gritL_ = l; gritR_ = r; }
                const float steps = std::pow(2.0f, 15.0f - 10.0f * k);
                l = std::round(gritL_ * steps) / steps;
                r = std::round(gritR_ * steps) / steps;
            }
            // STATIC: crackle that follows the record's speed
            if (s.bStatic > 0.0f)
            {
                const float k = s.bStatic / 127.0f;
                if (bentRng_.uni() < k * 40.0f * std::min(3.0f, speed) / fs_) { crackle_ = (0.04f + 0.1f * bentRng_.uni()) * k * (bentRng_.uni() < 0.5f ? -1.0f : 1.0f); }
                const float c = crackle_ - crackleZ_;
                crackleZ_ = crackle_;
                crackle_ *= 0.82f;
                l += c; r += c * 0.9f;
            }
        }
    }

    void clearBent()
    {
        bounceLast_ = -1.0f; bounceLeft_ = 0; bounceTimer_ = 0;
        wowPh_ = 0.0f; wowPh2_ = 0.3f; wowXPrev_ = 0.0;
        gritCount_ = 0; gritL_ = gritR_ = 0.0f;
        crackle_ = crackleZ_ = 0.0f;
        skipFadeLen_ = 1;
        panCur_ = 0.0f;
    }

    // ---- TONE: a one-pole tilt on the scratch only (left of noon darker, right of noon thinner) --------------------
    void setTone(float v)
    {
        if (v == toneV_) return;
        toneV_ = v;
        toneLp_ = toneHp_ = false;
        if (v < 63.5f)
        {
            const float fc = 18000.0f * std::pow(1500.0f / 18000.0f, (64.0f - v) / 64.0f);
            lpA_ = 1.0f - std::exp(-2.0f * kPi * std::min(fc, 0.45f * fs_) / fs_);
            toneLp_ = true;
        }
        else if (v > 64.5f)
        {
            const float fc = 20.0f * std::pow(600.0f / 20.0f, (v - 64.0f) / 63.0f);
            hpA_ = std::exp(-2.0f * kPi * fc / fs_);
            toneHp_ = true;
        }
    }
    void toneProcess(float& l, float& r)
    {
        if (toneLp_) { lpL_ += (l - lpL_) * lpA_; lpR_ += (r - lpR_) * lpA_; l = lpL_; r = lpR_; }
        if (toneHp_)
        {
            const float yl = hpA_ * (hpL_ + l - hpxL_), yr = hpA_ * (hpR_ + r - hpxR_);
            hpxL_ = l; hpxR_ = r; hpL_ = yl; hpR_ = yr; l = yl; r = yr;
        }
    }

    // state
    std::vector<float> ring_[kLevels][2];
    int64_t size_[kLevels] = {};
    int64_t w_[kLevels] = {};
    int64_t oldest_ = 0;
    int64_t guard_ = 192;
    std::array<Pattern, kNumPatterns> patterns_;
    Settings set_;
    Session sess_;
    float rsCur_ = 0.0f, swingCur_ = 0.5f, reachK_ = 0.001f;
    bool smInit_ = false;
    float fs_ = 44100.0f, smooth_ = 0.01f, beatStep_ = 0.004f, engageStep_ = 0.005f;
    float gateLin_ = 0.0f, gateTarget_ = 0.0f, beatCur_ = 1.0f, levelCur_ = 1.0f, deckCur_ = 1.0f, engageCur_ = 1.0f;
    bool clockInit_ = false, wasHost_ = false, latchPrev_ = false, latchOn_ = false, armed_ = false, frozenByHold_ = false;
    double freePpq_ = 0.0, lastPpq_ = 0.0, expectPpq_ = 0.0, armAt_ = 0.0, latchStart_ = 0.0, lastBpm_ = 90.0;
    Rng feelRng_{ 0x1234567u }, bentRng_{ 0xC41295u };
    // tone
    float toneV_ = -1.0f, lpA_ = 1.0f, hpA_ = 1.0f, lpL_ = 0, lpR_ = 0, hpL_ = 0, hpR_ = 0, hpxL_ = 0, hpxR_ = 0;
    bool toneLp_ = false, toneHp_ = false;
    // bent
    float bounceLast_ = -1.0f; int bounceLeft_ = 0, bounceTimer_ = 0;
    float wowPh_ = 0.0f, wowPh2_ = 0.3f; double wowXPrev_ = 0.0;
    int gritCount_ = 0; float gritL_ = 0, gritR_ = 0;
    float crackle_ = 0, crackleZ_ = 0;
    int skipFadeLen_ = 1;
    float panCur_ = 0.0f;
    bool bentWas_ = false;
    float vgCur_ = 0.0f, vgK_ = 0.02f, spdCur_ = 0.0f, throwK_ = 0.004f;
};

}  // namespace chz
