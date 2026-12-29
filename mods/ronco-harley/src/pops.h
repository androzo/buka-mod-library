// Pops from the exhaust: when to play them (PopRules) and how they sound (PopSound). The pops are cut out of the same
// package as the engine (preparar.py), POP_COUNT of them one after another, all of one length.
// No game or Windows calls here: the mod and the tests both use it.
#pragma once
#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <vector>

namespace ronco {

const float POP_LEVEL = 2.2f;  // of the pops over the engine, at 100 %

struct PopChoice {
    int up = 1;       // pops when a gear goes up
    int down = 2;     // ... when one goes down
    int lift = 5;     // ... when the throttle closes
    int gap = 90;     // ms between two
    int least = 1800; // rpm; below it there are none
};

// Says how many pops to play now. Once a frame, after Gearbox::step.
class PopRules {
public:
    // Asked after step(): the throttle is open again, so what is left isn't played.
    bool stops() const { return stopping; }

    // PEDAL 0 to 1: Throttle's, without the frames the controls miss. SHIFTS and GEAR are the gearbox's, RPM the higher of before and after.
    int step(float dt, float pedal, float rpm, int shifts, int gear, float shiftRpm, const PopChoice& want) {
        int play = 0;
        stopping = false;
        age += dt;
        const bool shifted = shifts != lastShifts;
        const bool up = gear > lastGear;
        lastShifts = shifts;
        lastGear = gear;
        if (pedal > 0.3f) {
            open += dt;
            top = std::max(top * (1 - std::min(1.0f, dt * 2)), rpm);
            stopping = lifting;
            lifting = false;
        } else if (pedal < 0.1f) {
            if (open > 0.45f && std::max(top, rpm) >= static_cast<float>(want.least)) {
                play = want.lift;
                lifting = play > 0;
            }
            open = 0;
            top = 0;
        }
        // switched on at speed, the gearbox first climbs from first gear: those changes aren't the player's
        if (shifted && age > 3 && shiftRpm >= static_cast<float>(want.least)) {
            if (up && pedal > 0.3f) play = want.up;
            else if (!up && gear > 0) play = std::max(play, want.down);  // into first it is nearly standing
        }
        return play;
    }
    void reset() { *this = PopRules(); }

private:
    int lastShifts = 0, lastGear = 0;
    float open = 0, top = 0, age = 0;
    bool lifting = false, stopping = false;
};

class PopSound {
public:
    static constexpr int POP_COUNT = 4, MOST = 12;

    // SOUND must outlive this and hold POP_COUNT pops.
    void use(const std::vector<float>* pops, int soundRate) {
        sound = pops && pops->size() >= POP_COUNT * 100 ? pops : nullptr;
        each = sound ? static_cast<int>(sound->size() / POP_COUNT) : 0;
        rate = soundRate;
        stop();
    }

    // COUNT more pops, GAP ms apart. Asked again while some are left, the longer of the two goes on.
    void burst(int count, int gapMs) {
        if (!sound || count <= 0) return;
        count = std::min(count, MOST);
        if (left <= 0) wait = 0;
        if (count > left) { left = count; all = count; }
        gap = static_cast<float>(std::max(30, std::min(400, gapMs))) * static_cast<float>(rate) / 1000;
    }
    // The ones already sounding end by themselves: they are a tenth of a second long.
    void stop() { left = 0; }
    bool idle() const { return left <= 0; }
    unsigned played() const { return shots; }  // since the start: goes up as each one begins

    float next() {
        if (!sound) return 0;
        if (left > 0 && (wait -= 1) <= 0) fire();
        float out = 0;
        for (Voice& v : voices) {
            if (v.at >= static_cast<float>(each - 1)) continue;
            const int i = static_cast<int>(v.at);
            const float part = v.at - static_cast<float>(i);
            const float a = (*sound)[static_cast<size_t>(v.from + i)], b = (*sound)[static_cast<size_t>(v.from + i) + 1];
            out += (a + (b - a) * part) * v.gain;
            v.at += v.step;
        }
        return out;
    }

private:
    struct Voice { int from = 0; float at = 1e9f, step = 1, gain = 0; };

    void fire() {
        const float done = 1 - static_cast<float>(left) / static_cast<float>(all);  // 0 for the first one
        int which = static_cast<int>(chance() * (POP_COUNT - 1));                   // never the same twice in a row
        if (which >= last) which++;
        last = which = std::min(which, POP_COUNT - 1);
        voices[turn] = Voice{which * each, 0, 0.85f + 0.30f * chance(), (0.60f + 0.40f * chance()) * (1 - 0.45f * done)};
        turn = (turn + 1) % VOICES;
        left--;
        shots++;
        wait = gap * (0.65f + 0.70f * chance()) * (1 + 0.6f * done);  // uneven, and slower towards the end
    }
    float chance() {
        seed = seed * 1664525u + 1013904223u;
        return static_cast<float>(seed >> 8) / 16777216.0f;
    }

    static constexpr int VOICES = 5;
    const std::vector<float>* sound = nullptr;
    int each = 0, rate = 48000, left = 0, all = 1, last = POP_COUNT, turn = 0;
    float gap = 4000, wait = 0;
    Voice voices[VOICES];
    uint32_t seed = 1903;
    unsigned shots = 0;
};

}  // namespace ronco
