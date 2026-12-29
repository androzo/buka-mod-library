// Works out an engine speed from the bike's speed and the throttle: the game doesn't tell a plugin its own.
// No game or Windows calls here: the mod and the tests both use it.
#pragma once
#include <algorithm>

namespace ronco {

class Gearbox {
public:
    static constexpr float IDLE = 1000, HIGHEST = 4900;  // the recording goes from 1100 to 5400

    // DT in seconds, SPEED in m/s, THROTTLE 0 to 1. Returns the engine speed in rpm.
    float step(float dt, float speed, float throttle) {
        static const float PER_MS[GEARS] = {290, 190, 134, 98, 74, 60};  // rpm for each m/s
        dt = std::max(0.0f, std::min(0.1f, dt));
        since += dt;
        shifting = std::max(0.0f, shifting - dt);
        if (speed < 1.0f) {
            gear = 0;
        } else if (since > 0.6f) {
            const float now = speed * PER_MS[gear];
            if (gear < GEARS - 1 && now > 2450 + 1950 * throttle) {
                shift(gear + 1, now);
                shifting = throttle > 0.3f ? 0.15f : 0.0f;
            } else if (gear > 0 && now < 1450 + 650 * throttle && speed * PER_MS[gear - 1] < 2400 + 1800 * throttle) {
                shift(gear - 1, speed * PER_MS[gear - 1]);
            }
        }
        float wanted = std::max(IDLE, speed * PER_MS[gear]);
        if (speed < 1.0f) wanted = IDLE + 3500 * throttle;                                   // standing: the clutch is in
        else if (gear == 0) wanted = std::max(wanted, IDLE + 1100 * throttle);  // pulling away
        const float pace = speed < 1.0f ? (wanted > rpm ? 2.6f : 1.9f) : since < 0.5f ? 6.0f : 9.0f;
        rpm += (wanted - rpm) * std::min(1.0f, dt * pace);
        rpm = std::max(IDLE, std::min(HIGHEST, rpm));
        return rpm;
    }

    // The throttle as the engine feels it: eased for a moment while a gear goes in, never closed.
    float load(float throttle) const { return shifting > 0 ? throttle * 0.5f : throttle; }
    int shifts() const { return changes; }
    int gearNow() const { return gear; }
    float shiftRpm() const { return revs; }  // at the last change, the higher of before and after
    void reset() { *this = Gearbox(); }

private:
    static constexpr int GEARS = 6;
    void shift(int to, float most) { gear = to; revs = most; since = 0; changes++; }
    int gear = 0, changes = 0;
    float rpm = IDLE, since = 1, shifting = 0, revs = 0;
};

// The throttle, 0 to 1, without the gaps that would be heard as letting go and pulling again.
class Throttle {
public:
    // PEDAL: what the known controls say, 0 when none is held.
    float step(float dt, float speed, float pedal) {
        if (dt > 0.0001f && dt < 0.2f) {
            rate += (std::max(-20.0f, std::min(20.0f, (speed - before) / dt)) - rate) * std::min(1.0f, dt * 4);
        }
        before = speed;
        known = known || pedal > 0.1f;
        if (known) {  // let go only after 0.15 s without it: the controls can miss a frame
            away = pedal > 0.05f ? 0 : away + dt;
            if (pedal > 0.05f || away > 0.15f) held = pedal;
            return held;
        }
        // Controls this doesn't know: a bike that keeps its speed has the throttle open; one let go slows down.
        if (speed < 1 || rate < -0.9f) open = false;
        else if (rate > -0.3f) open = true;
        return open ? std::max(0.35f, std::min(1.0f, rate / 5.0f)) : 0.0f;
    }
    // Another ride: which controls are used is remembered.
    void rest() { rate = held = away = 0; open = false; }

private:
    float before = 0, rate = 0, held = 0, away = 0;
    bool known = false, open = false;
};

}  // namespace ronco
