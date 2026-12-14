// Chirpz.cpp - Chirpz: a scratch pedal for standalone MPCs. It listens to the track, puts the last beat (or bar) of
// it on a record, and a hand scratches that record in time with the MPC: chirps, babies, transformers, flares, crabs
// and more, with a crossfader that cuts clean, record inertia and a motor that pulls the record back up to speed.
// A pedal of our own design, plus our own output level and a BENT page of bends.
//
// SPDX-License-Identifier: MIT
//
// The DSP lives in src/chirp_engine.h and src/chirp_patterns.h, the parameter list in src/chirp_params.h and the
// factory programs in src/chirp_programs.h (all shared with the tests). This file feeds the engine the parameters and
// the MPC's transport.
//
// Threads: Chirpz never calls the host (bar the preset report after a program pick, gc_preset_report.h), never writes
// its own parameters and starts no threads. LEDs are drawn by the skin straight from the footswitch parameters.
// prepare()/reset() can arrive on the UI thread while process() runs (host contract), so they only raise a flag and
// the engine is prepared / reset at the start of the next block, on the audio thread. The record (about 7.5 MB) is
// allocated once, in the constructor; nothing is allocated after that.
//
// MIDI: the MPC gives effects no MIDI, so the pattern is picked with a knob (and its Q-Link), not with pads.

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "chirp_engine.h"
#include "chirp_params.h"
#include "chirp_programs.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

using namespace chp;

class Chirpz : public mpc::Plugin
{
public:
    Chirpz() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        auto knob = [&](const char* id, const char* name, int idx) { addParam(floatParam(id, name, 0.0f, 127.0f, defaultValue(idx), "", 0)); };
        auto choice = [&](const char* id, const char* name, std::vector<std::string> c, int idx) { addParam(choiceParam(id, name, std::move(c), (int)defaultValue(idx))); };
        auto toggle = [&](const char* id, const char* name, int idx) { addParam(boolParam(id, name, defaultValue(idx) > 0.5f)); };
        std::vector<std::string> pats, fills;
        for (int i = 0; i < chz::kNumPatterns; ++i) pats.emplace_back(chz::patternName(i));
        for (int i = 0; i < chz::kNumFills; ++i) fills.emplace_back(chz::fillName(i));
        // param 0: LEVEL (the host nudges parameter 0 on every load: an output level is harmless)
        knob("level", "Level", kLevel);                       // output level, square law: 100 = unity, 127 = +4.2 dB
        // RECORD: what goes on the deck
        choice("grab", "Grab", { "1/8", "Beat", "Half Bar", "Bar" }, kGrab);   // how much of the track's end is grabbed
        knob("cue", "Cue", kCue);                             // where in the grab the needle drops: start .. end
        toggle("hold", "Hold", kHold);                        // keep the record on the deck between scratches
        // HAND: how the record is moved
        choice("pattern", "Pattern", pats, kPattern);         // the scratch
        knob("reach", "Reach", kReach);                       // how far a stroke moves the record: 25 ms .. 600 ms of audio
        choice("rate", "Rate", { "Half", "Normal", "Double" }, kRate);   // the pattern at half, normal or double time
        // MIXER: when the scratch comes in, and how loud
        choice("fill", "Fill", fills, kFill);                 // the beat(s) or bar at the end of every N bars
        knob("beat", "Beat", kBeat);                          // the track's level under a scratch: off .. +4.2 dB
        knob("deck", "Deck", kDeck);                          // the scratch's level: off .. +4.2 dB
        // footswitches
        toggle("scratch", "Scratch", kScratch);               // SCRATCH: latching, the hand stays on from the next QUANTIZE step
        toggle("engage", "Engage", kEngage);                  // BYPASS
        // MORE
        toggle("snap", "Snap", kSnap);                        // the needle moves to just before the first hit after the cue
        knob("pitch", "Pitch", kPitch);                       // the deck's pitch fader: -8 % .. +8 % (the motor's speed)
        choice("speed", "Speed", { "33", "45", "78" }, kSpeed);   // the platter's speed: how fast a release runs
        knob("feel", "Feel", kFeel);                          // the hand's human timing and travel: robot .. loose
        choice("curve", "Curve", { "Hard", "Medium", "Soft" }, kCurve);   // the crossfader's cut: 0.6 / 2 / 7 ms
        toggle("hamster", "Hamster", kHamster);               // the fader reversed
        knob("tone", "Tone", kTone);                          // the scratch's EQ: darker .. flat (noon) .. thinner
        choice("end", "End", { "Cut", "Ride", "Spin" }, kEnd);   // how a fill finishes: fader cut, release, backspin
        choice("quantize", "Quantize", { "1/16", "1/8", "Beat", "Bar" }, kQuantize);   // when SCRATCH starts
        knob("swing", "Swing", kSwing);                       // the hand's swing: straight (50 %) .. 75 %
        knob("width", "Width", kWidth);                       // the scratch's stereo width: mono .. as recorded
        // BENT page: bends on the pedal's board. Plugin-only; all inert while Bend is down (the stock pedal, bit for bit).
        knob("b_wow", "Wow", kBWow);                          // the clock wobbles: the record warps
        knob("b_skip", "Skip", kBSkip);                       // address lines jump: the needle skips grooves
        knob("b_drag", "Drag", kBDrag);                       // the platter servo sluggish: strokes lag, the motor is weak
        knob("b_grit", "Grit", kBGrit);                       // RAM words trimmed: the record loses bits and rate
        knob("b_static", "Static", kBStatic);                 // a hand on the preamp: crackle that follows the record
        knob("b_bounce", "Bounce", kBBounce);                 // the fader's contacts chatter at every cut
        choice("b_flip", "Flip", { "Stock", "Reverse", "Ping-Pong" }, kBFlip);   // the record read backwards, or cuts thrown side to side
        addParam(boolParam("b_bend", "Bend", false));         // the master toggle: down = stock
        if (numParams() != kNumParams) mpc::log("Chirpz: parameter count mismatch");
        for (int i = 0; i < numParams() && i < kNumParams; ++i)
            if (param(i).def != defaultValue(i)) mpc::log("Chirpz: parameter default mismatch");

        for (const ProgDef& p : programs()) addProgram(p.name, programValues(p));
        engine_.prepare(44100.0f);
    }

    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        pendingFs_.store(sampleRate > 1000.0 ? sampleRate : 44100.0, std::memory_order_release);
        resetPending_.store(true, std::memory_order_release);
    }

    void reset() override { resetPending_.store(true, std::memory_order_release); }

    void process(mpc::ProcessContext& ctx) override
    {
        const double newFs = pendingFs_.exchange(0.0, std::memory_order_acq_rel);
        if (newFs > 0.0) { engine_.prepare((float)newFs); resetPending_.store(true); }

        const int n = ctx.numFrames;
        if (ctx.numInputs < 1 || ctx.numOutputs < 1 || !ctx.inputs || !ctx.outputs) return;
        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 ? ctx.inputs[1] : ctx.inputs[0];
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        if (!inL || !outL || n <= 0) return;
        if (!inR) inR = inL;
        if (!outR) outR = outL;

        float v[kNumParams];
        for (int i = 0; i < kNumParams; ++i) v[i] = get(i);
        engine_.set(toSettings(v));
        if (resetPending_.exchange(false, std::memory_order_acq_rel)) engine_.reset();

        chz::Clock clk;
        const mpc::Transport& t = ctx.transport;
        clk.running = t.valid && t.playing && t.ppqValid && t.tempoValid;
        clk.tempoValid = t.valid && t.tempoValid;
        clk.bpm = t.bpm;
        clk.ppq = t.ppqPos;
        clk.barStartPpq = t.barStartPpq;
        clk.num = t.timeSigNumerator;
        clk.den = t.timeSigDenominator;

        // in chunks, so the mono-output case can use a scratch right channel (the in-place contract holds for both)
        for (int done = 0; done < n;)
        {
            const int blk = std::min(kChunk, n - done);
            engine_.process(inL + done, inR + done, outL + done, outR == outL ? scratch_ : outR + done, blk, clk);
            const double adv = (double)blk * clk.bpm / (60.0 * engine_.sampleRate());
            clk.ppq += adv;
            done += blk;
        }
    }

    bool formatValue(int index, float v, std::string& out) override
    {
        char buf[48];
        const int iv = (int)std::lround(v);
        auto pct = [&](float x) { std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(x / 127.0f * 100.0f)); return std::string(buf); };
        auto db = [&](float g) {
            if (g <= 1e-6f) return std::string("Off");
            std::snprintf(buf, sizeof buf, "%+.1f dB", 20.0 * std::log10((double)g));
            return std::string(buf);
        };
        switch (index)
        {
            case kLevel: out = db(chz::outGain(v)); return true;
            case kBeat: out = db(chz::beatGain(v)); return true;
            case kDeck: out = db(chz::deckGain(v)); return true;
            case kCue: out = pct(v); return true;
            case kReach: std::snprintf(buf, sizeof buf, "%d ms", (int)std::lround(chz::reachSeconds(v) * 1000.0f)); out = buf; return true;
            case kPitch: std::snprintf(buf, sizeof buf, "%+.1f %%", (double)(chz::pitchShare(v) * 100.0f)); out = buf; return true;
            case kFeel: out = iv <= 0 ? "Robot" : pct(v); return true;
            case kTone:
                if (std::fabs(v - 64.0f) < 0.5f) out = "Flat";
                else { std::snprintf(buf, sizeof buf, v < 64.0f ? "Dark %d" : "Thin %d", (int)std::lround(std::fabs(v - 64.0f))); out = buf; }
                return true;
            case kSwing: std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(chz::swingShare(v) * 100.0f)); out = buf; return true;
            case kWidth: out = iv <= 0 ? "Mono" : pct(v); return true;
            case kBWow: case kBSkip: case kBDrag: case kBGrit: case kBStatic: case kBBounce:
                out = iv <= 0 ? "Off" : pct(v); return true;
            default: break;
        }
        if (index < kNumParams && param(index).kind == mpc::Param::Kind::Float)
        {
            std::snprintf(buf, sizeof buf, "%d", iv);
            out = buf; return true;
        }
        return false;
    }

private:
    static constexpr int kChunk = 256;

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Chirpz";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('C', 'h', 'p', 'z');   // == "uid" in plugin.json
        i.version = 1000;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.sendsMidi = false;
        i.wantsMidi = false;   // the MPC gives effects no MIDI (host contract)
        i.tailSamples = 0;     // a scratch ends with its fill; nothing rings on
        return i;
    }

    chz::Engine engine_;
    float scratch_[kChunk] = {};
    // deferred prepare / reset (set from any thread, done on the audio thread)
    std::atomic<double> pendingFs_{ 0.0 };
    std::atomic<bool> resetPending_{ true };
};

GC_PLUGIN_ENTRY(Chirpz)
