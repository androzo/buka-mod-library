// Plays an engine from a real recording cut into engine cycles (two turns of the crank: both cylinders fire once).
// Each cycle knows its engine speed. For the speed wanted, cycles recorded near it are laid one after another, two
// cycles long with a Hann window, a period apart: the sound keeps its own tone, with no loop to hear and no pitch bend.
// Slower than recorded, the recording itself plays slower, as a tape would: an idle stays one unbroken piece.
// No game or Windows calls here: the mod and the tests use it.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <vector>

namespace ronco {

static const float PI = 3.14159265f;

enum Kind { PULLING, CLOSED, IDLING };

struct Cycle {
    int middle;    // the sample both halves of the window meet at
    int period;    // samples
    int kind;      // PULLING, CLOSED or IDLING: what the engine was doing when it was recorded
    float gain;    // evens out one cycle against its neighbours
};

struct Bank {
    int rate = 48000;
    std::vector<float> sound;
    std::vector<Cycle> cycles;
    float slowest() const { return limit(true); }  // of the sweeps: the idle is above it
    float fastest() const { return limit(false); }
    float rpm(const Cycle& c) const { return 120.0f * rate / c.period; }

private:
    float limit(bool low) const {
        float best = low ? 1e9f : 0;
        for (const Cycle& c : cycles) best = low ? std::min(best, rpm(c)) : std::max(best, rpm(c));
        return best;
    }
};

// Leaves out the cycles with a pop: a peak, or a sharpness (the largest step between samples), well above what is usual
// near their engine speed. One of them coming round again and again is heard at once. Returns how many went.
inline int dropPops(Bank& bank) {
    struct Look { float speed, peak, step; int kind; };
    std::vector<Look> looks;
    for (const Cycle& c : bank.cycles) {
        Look k{std::log(bank.rpm(c)), 0, 0, c.kind};
        const int from = std::max(1, c.middle - c.period), to = std::min(static_cast<int>(bank.sound.size()), c.middle + c.period);
        for (int i = from; i < to; i++) {
            const float v = bank.sound[static_cast<size_t>(i)];
            k.peak = std::max(k.peak, std::fabs(v) * c.gain);
            k.step = std::max(k.step, std::fabs(v - bank.sound[static_cast<size_t>(i) - 1]) * c.gain);
        }
        looks.push_back(k);
    }
    std::vector<Cycle> kept;
    std::vector<float> peaks, steps;
    for (size_t i = 0; i < looks.size(); i++) {
        peaks.clear();
        steps.clear();
        for (const Look& other : looks)
            if (other.kind == looks[i].kind && std::fabs(other.speed - looks[i].speed) < 0.12f) {
                peaks.push_back(other.peak);
                steps.push_back(other.step);
            }
        const auto middle = [](std::vector<float>& v) {
            std::nth_element(v.begin(), v.begin() + static_cast<std::ptrdiff_t>(v.size() / 2), v.end());
            return v[v.size() / 2];
        };
        if (looks[i].kind == IDLING || looks[i].peak < middle(peaks) * 1.35f && looks[i].step < middle(steps) * 1.7f) kept.push_back(bank.cycles[i]);
    }
    const int gone = static_cast<int>(bank.cycles.size() - kept.size());
    bank.cycles = kept;
    return gone;
}

class Player {
public:
    explicit Player(const Bank& b) : bank(b), used(b.cycles.size(), -1000) {}

    // RPM and LOAD (0 to 1) can be set as often as wanted: they are looked at when a cycle starts.
    float next(float rpm, float load) {
        if (bank.cycles.empty()) return 0;
        if (wait <= 0) start(rpm, load);
        wait -= 1;
        float out = 0;
        for (Voice& v : voices) {
            if (v.at >= v.length) continue;
            const float w = 0.5f - 0.5f * std::cos(2 * PI * v.at / v.length);
            const int i = v.from + static_cast<int>(v.at);
            const float part = v.at - std::floor(v.at);
            v.at += v.step;
            if (i >= 0 && i + 1 < static_cast<int>(bank.sound.size())) {
                const float a = bank.sound[static_cast<size_t>(i)], b = bank.sound[static_cast<size_t>(i) + 1];
                out += (a + (b - a) * part) * w * v.gain;
            }
        }
        return out;
    }

    size_t lastCycle() const { return last; }  // for the tests

private:
    struct Voice { int from = 0; float length = 0, at = 0, step = 1, gain = 0; };

    void start(float rpm, float load) {
        rpm = std::max(bank.slowest() * 0.80f, std::min(bank.fastest() * 1.10f, rpm));
        const bool closed = load < 0.05f;
        const int kind = !closed ? PULLING : rpm > bank.slowest() * 1.25f ? CLOSED : IDLING;
        size_t best = 0;
        float cost = 1e9f;
        // The idle goes round in the order it was recorded, which is how it keeps its uneven beat; its end joins its start.
        const bool round = kind == IDLING && count > 0 && bank.cycles[last].kind == IDLING;
        if (round) {
            best = (last + 1) % bank.cycles.size();
            while (bank.cycles[best].kind != IDLING) best = (best + 1) % bank.cycles.size();
        }
        for (size_t i = 0; !round && i < bank.cycles.size(); i++) {
            const Cycle& c = bank.cycles[i];
            float now = std::fabs(std::log(bank.rpm(c) / rpm)) * 20;                  // 5 % off costs 1
            if (c.kind != kind) now += 20;  // never mixed: with the throttle held, a cycle of the closed one is heard as letting go
            if (count - used[i] < 14) now += 3.0f * (1 - static_cast<float>(count - used[i]) / 14);  // not the same again soon
            if (i != last + 1) now += 0.35f;                                          // the next one recorded fits best
            now += chance() * 0.35f;
            if (now < cost) { cost = now; best = i; }
        }
        const Cycle& c = bank.cycles[best];
        used[best] = count++;
        last = best;
        const float period = 120.0f * bank.rate / rpm;
        const float slower = period / static_cast<float>(c.period);
        if (slower > 1) {
            voices[turn] = Voice{c.middle - c.period, static_cast<float>(c.period * 2), 0, 1 / slower, c.gain};
            turn = (turn + 1) % VOICES;
            wait += period;
            return;
        }
        // two periods of the recording, or of what is wanted when that is shorter: the windows always add up to one
        const int half = static_cast<int>(period);
        Voice& v = voices[turn];
        turn = (turn + 1) % VOICES;
        v = Voice{c.middle - half, static_cast<float>(half * 2), 0, 1, c.gain};
        wait += period;
    }

    float chance() {
        seed = seed * 1664525u + 1013904223u;
        return static_cast<float>(seed >> 8) / 16777216.0f;
    }

    static const int VOICES = 4;
    const Bank& bank;
    std::vector<int> used;
    Voice voices[VOICES];
    int turn = 0, count = 0;
    size_t last = 0;
    float wait = 0;
    uint32_t seed = 107;
};

}  // namespace ronco
