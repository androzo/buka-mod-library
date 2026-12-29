// Checks the engine sound without the game or speakers: sound_check ASI
// Reads the bank out of the built .asi, as the mod does, and rides with it.
#include <cstdio>

#include "../src/gearbox.h"
#include "../src/ronco.h"
#include <psapi.h>

static int g_bad, g_all;
static void check(bool ok, const char* what, float value) {
    g_all++;
    if (!ok) g_bad++;
    printf("%s %s (%.3f)\n", ok ? "pass" : "FAIL", what, value);
}

static const void* part(HMODULE m, int id, size_t* size) {
    const HRSRC r = FindResourceW(m, MAKEINTRESOURCEW(id), MAKEINTRESOURCEW(10));
    if (!r) return nullptr;
    *size = SizeofResource(m, r);
    return LockResource(LoadResource(m, r));
}

int main(int argc, char** argv) {
    HMODULE m = argc > 1 ? LoadLibraryExA(argv[1], nullptr, LOAD_LIBRARY_AS_DATAFILE) : nullptr;
    size_t a = 0, b = 0;
    const void* wav = m ? part(m, 1, &a) : nullptr;
    const void* text = m ? part(m, 2, &b) : nullptr;
    ronco::Bank bank;
    if (!ronco::readBank(wav, a, static_cast<const char*>(text), b, bank)) { printf("FAIL no bank in the .asi\n"); return 1; }
    check(bank.cycles.size() > 300, "cycles in the .asi", static_cast<float>(bank.cycles.size()));
    int kinds[3] = {}, stray = 0;
    for (const ronco::Cycle& c : bank.cycles) kinds[c.kind]++;
    check(kinds[0] > 120 && kinds[1] > 120 && kinds[2] > 20, "fewest cycles of a kind", static_cast<float>(std::min(kinds[0], std::min(kinds[1], kinds[2]))));
    {  // the idle is only heard idling, and only it
        ronco::Player still(bank), pulling(bank);
        const size_t idleFrom = static_cast<size_t>(std::find_if(bank.cycles.begin(), bank.cycles.end(), [](const ronco::Cycle& c) { return c.kind == ronco::IDLING; }) - bank.cycles.begin());
        for (int i = 0; i < 20 * bank.rate; i++) {
            still.next(1000, 0);
            pulling.next(1200, 1);
            if (i % 100 == 0) stray += (still.lastCycle() < idleFrom) + (pulling.lastCycle() >= idleFrom);
        }
        // the idle comes out as it was recorded: played at its own speed, sample by sample, all the way round
        const ronco::Cycle& first = bank.cycles[idleFrom];
        ronco::Player exact(bank);
        const float own = bank.rpm(first) * 0.99999f;
        std::vector<float> heard;
        for (int i = 0; i < 9 * bank.rate; i++) heard.push_back(exact.next(own, 0));
        const int from = first.middle, size = static_cast<int>(kinds[2]) * first.period - 4 * first.period;
        double ab = 0, aa = 0, bb = 0;
        size_t begin = 0;
        for (size_t lag = 0; lag < static_cast<size_t>(size + 6 * first.period); lag += 1) {  // where the loop starts in what was heard
            double dot = 0;
            for (int k = 0; k < 3000; k += 3) dot += heard[lag + k] * bank.sound[static_cast<size_t>(from + k)];
            if (dot > ab) { ab = dot; begin = lag; }
        }
        ab = 0;
        for (int k = 0; k < 6 * first.period; k++) {
            const double a1 = heard[begin + k], b1 = bank.sound[static_cast<size_t>(from + k)];
            ab += a1 * b1; aa += a1 * a1; bb += b1 * b1;
        }
        check(ab / std::sqrt(aa * bb) > 0.9, "the idle against the recording", static_cast<float>(ab / std::sqrt(aa * bb)));
        check(stray == 0, "idle and pulling kept apart", static_cast<float>(stray));
    }
    ronco::Bank junk;
    check(!ronco::readBank("RIFF", 4, "1 2 3", 5, junk), "a broken bank is refused", 0);

    // holding any speed with any throttle, the gears settle
    int worst = 0;
    for (float speed = 0; speed < 70; speed += 0.37f)
        for (float throttle = 0; throttle <= 1; throttle += 0.25f) {
            ronco::Gearbox g;
            for (int i = 0; i < 600; i++) g.step(0.016f, speed, throttle);
            const int before = g.shifts();
            for (int i = 0; i < 1200; i++) g.step(0.016f, speed, throttle);
            worst = std::max(worst, g.shifts() - before);
        }
    check(worst == 0, "gears hunting at a steady speed", static_cast<float>(worst));

    // the throttle held: never a cycle of the closed one, whatever the engine speed
    int astray = 0;
    for (float hold = 1500; hold <= 4900; hold += 170) {
        ronco::Player steady(bank);
        for (int i = 0; i < 6 * bank.rate; i++) {
            steady.next(hold, 1);
            astray += bank.cycles[steady.lastCycle()].kind != ronco::PULLING;
        }
    }
    check(astray == 0, "throttle held, samples of the closed one", static_cast<float>(astray));
    {  // nor from the controls: a bike pulling hard through the gears, with a control that misses frames, then let go
        ronco::Gearbox box;
        ronco::Throttle hand, unknown;
        float v = 0, lowest = 1, lowestUnknown = 1, after = 1, afterUnknown = 1;
        for (int i = 0; i < 1500; i++) {
            const bool gas = i < 1200;
            v = gas ? std::min(50.0f, v + 0.112f) : v - 0.05f;
            const float shaken = v + 0.03f * std::sin(static_cast<float>(i) * 2.1f);  // what the game says isn't smooth
            const float t = hand.step(0.016f, shaken, gas && i % 40 > 5 ? 1.0f : 0.0f), u = unknown.step(0.016f, shaken, 0);
            box.step(0.016f, v, t);
            if (i > 60 && gas) { lowest = std::min(lowest, box.load(t)); lowestUnknown = std::min(lowestUnknown, u); }
            if (i == 1200 + 40) { after = t; afterUnknown = u; }
        }
        check(lowest > 0.3f, "the least load while the throttle is held", lowest);
        check(lowestUnknown > 0.3f, "the same with controls it doesn't know", lowestUnknown);
        check(after < 0.05f && afterUnknown < 0.05f, "closed soon after it is let go", std::max(after, afterUnknown));
    }

    // a ride: idle, full throttle to 45 m/s, cruise, brakes, idle
    ronco::Gearbox g;
    ronco::Player player(bank);
    float speed = 0, rpm = 1000, top = 0, low = 1e9f, high = 0, hush = 0, longest = 0, load = 0;
    bool sane = true;
    double idle = 0, pull = 0;
    std::vector<float> ride;
    for (int i = 0; i < 40 * bank.rate; i++) {
        const float t = static_cast<float>(i) / bank.rate;
        if (i % 800 == 0) {
            const float throttle = t > 5 && t < 20 ? 1.0f : t >= 20 && t < 26 ? 0.3f : 0.0f;
            if (t > 5 && t < 20) speed = std::min(45.0f, speed + 0.055f);
            if (t > 26) speed = std::max(0.0f, speed - 0.10f);
            rpm = g.step(800.0f / bank.rate, speed, throttle);
            load = g.load(throttle);
            low = std::min(low, rpm);
            high = std::max(high, rpm);
        }
        const float v = player.next(rpm, load);
        ride.push_back(v);
        sane = sane && std::isfinite(v);
        top = std::max(top, std::fabs(v));
        hush = std::fabs(v) < 0.0008f ? hush + 1 : 0;
        longest = std::max(longest, hush);
        if (t > 1 && t < 4) idle += v * v;
        if (t > 10 && t < 13) pull += v * v;
    }
    check(sane, "every sample is a number", 0);
    check(top > 0.3f && top < 2.5f, "peak", top);
    check(longest / bank.rate < 0.03f, "longest gap, in seconds", longest / bank.rate);
    check(low >= 990 && low < 1050, "idle rpm", low);
    check(high > 4000 && high <= 4900, "highest rpm", high);
    check(g.shifts() >= 6, "gears up and down", static_cast<float>(g.shifts()));
    const float ratio = static_cast<float>(std::sqrt(pull / idle));
    check(ratio > 1.8f && ratio < 8, "pulling is louder than idling by", ratio);

    // the pops are gone, and at high speed none comes round again and again
    std::vector<float> peaks;
    for (size_t i = 0; i < bank.cycles.size(); i++) {
        const ronco::Cycle& c = bank.cycles[i];
        if (bank.rpm(c) < 3000) continue;
        float most = 0;
        for (int k = std::max(0, c.middle - c.period); k < std::min(static_cast<int>(bank.sound.size()), c.middle + c.period); k++) most = std::max(most, std::fabs(bank.sound[static_cast<size_t>(k)]) * c.gain);
        peaks.push_back(most);
    }
    std::sort(peaks.begin(), peaks.end());
    check(peaks.back() / peaks[peaks.size() / 2] < 1.6f, "highest peak above 3000 rpm against the usual", peaks.back() / peaks[peaks.size() / 2]);
    ronco::Bank again = bank;
    const int more = ronco::dropPops(again);
    check(more == 0, "pops still there", static_cast<float>(more));

    std::vector<float> starter;
    int starterRate = 0;
    size_t s = 0;
    const void* starterWav = part(m, 3, &s);
    const bool starts = ronco::readSound(starterWav, s, starter, &starterRate) && starterRate == bank.rate;
    check(starts && starter.size() > 3u * static_cast<size_t>(bank.rate) / 2, "seconds of starter", static_cast<float>(starter.size()) / bank.rate);

    {  // the starter motor first, higher than the engine that comes after CRANK, and both loud enough
        const auto level = [&](float from, float to, bool high) {
            double sum = 0;
            const size_t a = static_cast<size_t>(from * bank.rate), b = static_cast<size_t>(to * bank.rate);
            for (size_t i = a + 1; i < b && i < starter.size(); i++) {
                const float v = high ? (starter[i] - starter[i - 1]) * 8 : starter[i];
                sum += v * v;
            }
            return static_cast<float>(std::sqrt(sum / static_cast<double>(b - a)));
        };
        const float crank = level(0.05f, 0.55f, false), engine = level(ronco::CRANK, ronco::CRANK + 0.5f, false);
        check(crank > 0.06f && engine > 0.2f, "the starter motor is loud enough", crank);
        check(level(0.05f, 0.55f, true) / crank > 2 * level(ronco::CRANK, ronco::CRANK + 0.5f, true) / engine, "the starter motor comes before the engine", crank / engine);
    }

    // the pops: when they come, and that they are heard over the engine
    std::vector<float> popSound;
    int popRate = 0;
    size_t p = 0;
    const void* popWav = part(m, 4, &p);
    const bool popsRead = ronco::readSound(popWav, p, popSound, &popRate);
    check(popsRead && popRate == bank.rate && popSound.size() % ronco::PopSound::POP_COUNT == 0,
          "seconds of pops", static_cast<float>(popSound.size()) / bank.rate);
    std::vector<float> popRide;
    int ups = 0, downs = 0, lifts = 0, stops = 0, fired = 0;
    {
        ronco::Gearbox box;
        ronco::PopRules rules;
        ronco::PopSound pops;
        pops.use(&popSound, bank.rate);
        const ronco::PopChoice want;
        float v = 0, r2 = 1000, l2 = 0, loudest = 0, usual = 0;
        for (int i = 0; i < 44 * bank.rate; i++) {
            const float t = static_cast<float>(i) / bank.rate;
            if (i % 800 == 0) {  // pulls away, lets go twice, opens again after 3 s and after a quarter, brakes to a stop
                const bool gas = (t > 2 && t < 12) || (t > 15 && t < 20) || (t > 20.25f && t < 24);
                v = std::max(0.0f, std::min(42.0f, v + (gas ? 0.055f : t > 27 ? -0.075f : -0.01f)));
                const float pedal = gas ? 1.0f : 0.0f;
                r2 = box.step(800.0f / bank.rate, v, pedal);
                l2 = box.load(pedal);
                const int play = rules.step(800.0f / bank.rate, pedal, r2, box.shifts(), box.gearNow(), box.shiftRpm(), want);
                ups += play == want.up; downs += play == want.down; lifts += play == want.lift; stops += rules.stops();
                if (rules.stops()) pops.stop();
                pops.burst(play, want.gap);
            }
            const float engine = player.next(r2, l2) * (0.80f + 0.35f * l2), bang = pops.next() * ronco::POP_LEVEL;
            if (t > 12 && t < 12.5f) { loudest = std::max(loudest, std::fabs(bang)); usual = std::max(usual, std::fabs(engine)); }
            popRide.push_back(engine + bang);
        }
        check(ups >= 3 && ups <= 8, "upshifts with a pop", static_cast<float>(ups));
        check(downs >= 2 && downs <= 5, "downshifts with pops", static_cast<float>(downs));
        check(lifts == 3, "throttle closed: pops", static_cast<float>(lifts));
        check(stops == 2, "throttle open again: they stop", static_cast<float>(stops));
        check(loudest > usual * 0.8f && loudest < usual * 6, "a pop against the engine", loudest / usual);
        // held at any speed, a wavering throttle gives none
        ronco::Gearbox still;
        ronco::PopRules calm;
        int wobble = 0;
        for (int i = 0; i < 6000; i++) {
            const float pedal = 0.55f + 0.42f * std::sin(static_cast<float>(i) * 0.1f);
            const float r3 = still.step(0.016f, 25, pedal);
            const int play = calm.step(0.016f, pedal, r3, still.shifts(), still.gearNow(), still.shiftRpm(), want);
            if (i > 600 && play) wobble++;
        }
        check(wobble == 0, "pops with a wavering throttle that never closes", static_cast<float>(wobble));
        // let go once after pulling: heard with a half-open trigger, with a control that misses frames and with an unknown one
        for (int kind = 0; kind < 3; kind++) {
            ronco::Gearbox b4;
            ronco::Throttle hand;
            ronco::PopRules r6;
            float v3 = 8;
            int at = 0, bursts = 0;
            for (int i = 0; i < 900; i++) {
                const bool gas = i < 600;
                v3 = std::max(0.0f, v3 + (gas ? 0.05f : -0.03f));
                const float pedal = !gas || kind == 2 ? 0.0f : kind == 0 ? 0.45f : i % 10 ? 1.0f : 0.0f;
                const float t3 = hand.step(0.016f, v3, pedal), r7 = b4.step(0.016f, v3, t3);
                if (r6.step(0.016f, t3, r7, b4.shifts(), b4.gearNow(), b4.shiftRpm(), want) == want.lift) { bursts++; at = i - 600; }
            }
            static const char* const WHO[] = {"let go of a half-open trigger: pops", "let go, controls that miss frames: pops", "let go, unknown controls: pops"};
            check(bursts == 1 && at >= 0 && at < 60, WHO[kind], static_cast<float>(bursts));
        }
        // opened again at any speed and after any pause, a gear going down at that moment or not: always stopped
        int missed = 0, tries = 0, early = 0;
        ronco::PopChoice many;
        many.lift = 12;
        for (float from = 8; from < 42; from += 0.31f)
            for (int pause = 5; pause < 150; pause += 7) {
                ronco::Gearbox b2;
                ronco::PopRules r4;
                float v2 = from;
                bool began = false, ended = false;
                for (int i = 0; i < 400 + pause; i++) {
                    const float pedal = i < 300 || i >= 300 + pause ? 1.0f : 0.0f;
                    if (pedal < 0.5f) v2 = std::max(0.0f, v2 - 0.12f);
                    const float r5 = b2.step(0.016f, v2, pedal);
                    const int play = r4.step(0.016f, pedal, r5, b2.shifts(), b2.gearNow(), b2.shiftRpm(), many);
                    if (i < 180 && play) early++;
                    if (i == 300) began = play == many.lift;
                    if (i == 300 + pause) ended = r4.stops();
                }
                if (began) { tries++; missed += !ended; }
            }
        check(tries > 1000 && missed == 0, "throttle open again, pops not stopped", static_cast<float>(missed));
        check(early == 0, "pops while the gearbox catches up", static_cast<float>(early));
        // as many as asked, and then silence
        pops.stop();
        for (int i = 0; i < bank.rate; i++) pops.next();
        const unsigned shotsBefore = pops.played();
        pops.burst(3, 350);  // far enough apart to count them: each is 0.14 s long
        bool on = false;
        int low2 = 0;
        for (int i = 0; i < 4 * bank.rate; i++) {
            const bool sounds = std::fabs(pops.next()) > 0.15f;
            low2 = sounds ? 0 : low2 + 1;
            if (sounds && !on) { fired++; on = true; }
            if (low2 > bank.rate / 25) on = false;
        }
        check(fired == 3 && pops.played() == shotsBefore + 3 && pops.idle() && low2 > bank.rate / 2, "three asked, three heard", static_cast<float>(fired));
    }
    if (argc > 3) {
        FILE* f = nullptr;
        if (!fopen_s(&f, argv[3], "wb") && f) {
            char head[44];
            memcpy(head, wav, 44);
            const uint32_t bytes = static_cast<uint32_t>(popRide.size() * 2), riff = bytes + 36;
            memcpy(head + 4, &riff, 4);
            memcpy(head + 40, &bytes, 4);
            fwrite(head, 1, 44, f);
            for (float v : popRide) {
                const int16_t q = static_cast<int16_t>(std::tanh(v * 1.5f) * 0.95f * 32767);
                fwrite(&q, 2, 1, f);
            }
            fclose(f);
        }
    }

    if (argc > 2) {  // a listening copy: the starter, then the ride, then half a minute fast
        std::vector<float> all;
        const size_t join = starter.size() - static_cast<size_t>(bank.rate * 0.6f);
        for (size_t i = 0; i < join + ride.size(); i++) {
            const float k = i < join ? 1.0f : std::max(0.0f, 1 - static_cast<float>(i - join) / (0.6f * bank.rate));
            const float a1 = i < starter.size() ? starter[i] : 0, b1 = i < join ? 0 : ride[i - join];
            all.push_back(a1 * std::sqrt(k) + b1 * std::sqrt(1 - k));
        }
        ronco::Gearbox fast;
        for (int i = 0; i < 12 * bank.rate; i++) {
            if (i % 800 == 0) rpm = fast.step(800.0f / bank.rate, 40, 1);
            all.push_back(player.next(rpm, 1));
        }
        FILE* f = nullptr;
        if (!fopen_s(&f, argv[2], "wb") && f) {
            char head[44];
            memcpy(head, wav, 44);
            const uint32_t bytes = static_cast<uint32_t>(all.size() * 2), riff = bytes + 36;
            memcpy(head + 4, &riff, 4);
            memcpy(head + 40, &bytes, 4);
            fwrite(head, 1, 44, f);
            for (float v : all) {
                const int16_t q = static_cast<int16_t>(std::tanh(v * 1.5f) * 0.95f * 32767);
                fwrite(&q, 2, 1, f);
            }
            fclose(f);
        }
    }

    {  // the starter on the real speakers, too low to hear; the player gets off half way
        ronco::Speaker& one = *new ronco::Speaker;
        const char* why = "";
        const bool open = one.open(m, &why);
        const auto ride = [&](int ms) { for (int k = 0; k < ms / 10; k++) { one.set(1000, 0, 0.002f, 0); Sleep(10); } };
        ride(300);
        const bool before = one.isStarting();
        one.start();
        ride(700);
        const bool during = one.isStarting();
        for (int k = 0; k < 100; k++) { one.rest(); Sleep(10); }
        ride(300);
        check(open && !before && during, "the starter plays when asked", during);
        check(!one.isStarting(), "a starter cut short isn't carried on", one.isStarting());
        one.start();
        ride(100);
        one.hurry();
        ride(400);
        const bool cranks = one.isStarting();
        ride(1000);
        check(cranks && !one.isStarting(), "a moving bike ends the starter, but not before the engine catches", cranks);
        one.pop(12, 300, 1);
        ride(300);
        const bool popped = one.isPopping() && one.popsPlayed() >= 1 && one.popsPlayed() <= 4;  // Sleep(10) takes up to 16 ms
        one.stopPops();
        ride(150);
        check(one.hasPops() && popped && !one.isPopping(), "pops start and stop on the speakers", popped);
        one.stopPops();
        one.pop(6, 200, 1);  // both before the sound's thread looks
        ride(100);
        check(one.isPopping(), "stop and then play, in one go", one.isPopping());
        one.forget();
    }

    // mod reloads: the real speakers, at volume 0
    PROCESS_MEMORY_COUNTERS_EX before{}, after{};
    bool opened = true;
    ronco::Speaker& speaker = *new ronco::Speaker;
    for (int i = 0; i < 24; i++) {
        const char* why = "";
        opened = speaker.open(m, &why) && opened;
        speaker.start();
        for (int k = 0; k < 3; k++) { speaker.set(2000, 1, 0, 5); Sleep(10); }
        speaker.rest();
        speaker.forget();
        if (i == 3) GetProcessMemoryInfo(GetCurrentProcess(), reinterpret_cast<PROCESS_MEMORY_COUNTERS*>(&before), sizeof before);
    }
    GetProcessMemoryInfo(GetCurrentProcess(), reinterpret_cast<PROCESS_MEMORY_COUNTERS*>(&after), sizeof after);
    const float grown = (static_cast<float>(after.PrivateUsage) - static_cast<float>(before.PrivateUsage)) / 1048576.0f;
    check(opened, "the speakers open every time", 0);
    check(grown < 6, "MB more after 20 reloads", grown);
    printf("PASS: %d of %d\n", g_all - g_bad, g_all);
    return g_bad ? 1 : 0;
}
