// The engine sound on the speakers: engine_bank.h's player through XAudio2. The recording is inside the .asi (ronco.rc).
//
// Threads: open, set, rest and close are called from the script thread only. XAudio2 calls OnBufferEnd on its own thread,
// which makes the next 10 ms; the two share only the atomics. If set() stops being called (a loading screen, a frozen
// game), the sound fades out by itself.
#pragma once
#include <windows.h>
#include <combaseapi.h>
#include <xaudio2.h>

#include <atomic>
#include <cstdlib>
#include <cstring>
#include <new>
#include <string>
#include <vector>

#include "engine_bank.h"
#include "pops.h"

namespace ronco {

// A mono 16-bit WAV with a 44-byte header.
inline bool readSound(const void* wav, size_t wavSize, std::vector<float>& sound, int* rateOut) {
    if (!wav || wavSize < 46) return false;
    const char* bytes = static_cast<const char*>(wav);
    if (memcmp(bytes, "RIFF", 4) || memcmp(bytes + 36, "data", 4)) return false;
    int32_t rate = 0;
    memcpy(&rate, bytes + 24, 4);
    if (rate < 8000 || rate > 192000) return false;
    *rateOut = rate;
    sound.resize((wavSize - 44) / 2);
    for (size_t i = 0; i < sound.size(); i++) {
        int16_t v;
        memcpy(&v, bytes + 44 + i * 2, 2);
        sound[i] = static_cast<float>(v) / 32768.0f;
    }
    return true;
}

// The bank preparar.py writes: the sound, and a line for each cycle.
inline bool readBank(const void* wav, size_t wavSize, const char* text, size_t textSize, Bank& bank) {
    if (!text || !readSound(wav, wavSize, bank.sound, &bank.rate)) return false;
    const int rate = bank.rate;
    bank.cycles.clear();
    const std::string lines(text, textSize);
    const char* at = lines.c_str();
    for (;;) {
        char* end = nullptr;
        const long middle = strtol(at, &end, 10);
        if (end == at) break;
        const long period = strtol(end, &end, 10);
        const long kind = strtol(end, &end, 10);
        const float gain = strtof(end, &end);
        at = end;
        if (middle > 0 && middle < static_cast<long>(bank.sound.size()) && period > rate / 100 && period < rate / 2 && gain > 0 && gain < 4 && kind >= PULLING && kind <= IDLING)
            bank.cycles.push_back({static_cast<int>(middle), static_cast<int>(period), static_cast<int>(kind), gain});
    }
    for (int i = 0; i < 8 && dropPops(bank) > 0; i++) {}  // without the worst ones, what is usual goes down a little
    return bank.cycles.size() >= 20;
}

// Seconds of the starter's recording before the running engine's (preparar.py, partida): heard even if the bike moves off.
const float CRANK = 0.82f;

class Speaker : IXAudio2VoiceCallback, IXAudio2EngineCallback {
public:
    // Safe to call again. FALSE when it can't; WHY says it in a few words.
    bool open(HMODULE module, const char** why) {
        if (voice) return true;
        if (!player) {
            const void* wav = nullptr;
            const void* text = nullptr;
            size_t wavSize = 0, textSize = 0;
            if (!resource(module, 1, &wav, &wavSize) || !resource(module, 2, &text, &textSize) ||
                !readBank(wav, wavSize, static_cast<const char*>(text), textSize, bank))
                return *why = "the recording inside the mod can't be read", false;
            int rate = 0;
            if (!resource(module, 3, &wav, &wavSize) || !readSound(wav, wavSize, starter, &rate) || rate != bank.rate) starter.clear();
            starterAt = starter.size();
            if (!resource(module, 4, &wav, &wavSize) || !readSound(wav, wavSize, popSound, &rate) || rate != bank.rate) popSound.clear();
            pops.use(&popSound, bank.rate);
            player = new (std::nothrow) Player(bank);
            if (!player) return *why = "no memory", false;
        }
        broken = false;
        // XAudio2 finds the speakers through COM. This turns it on for the process and leaves the game's thread as it is.
        if (!com && FAILED(CoIncrementMTAUsage(&com))) com = nullptr;
        code = XAudio2Create(&engine, 0, XAUDIO2_DEFAULT_PROCESSOR);
        if (FAILED(code)) {
            engine = nullptr;
            return *why = "XAudio2 doesn't start", false;
        }
        engine->RegisterForCallbacks(this);
        WAVEFORMATEX format{};
        format.wFormatTag = WAVE_FORMAT_IEEE_FLOAT;
        format.nChannels = 1;
        format.nSamplesPerSec = static_cast<DWORD>(bank.rate);
        format.wBitsPerSample = 32;
        format.nBlockAlign = 4;
        format.nAvgBytesPerSec = format.nSamplesPerSec * 4;
        code = engine->CreateMasteringVoice(&master);
        if (FAILED(code)) {
            master = nullptr;
            close();
            return *why = "no sound device", false;
        }
        code = engine->CreateSourceVoice(&voice, &format, 0, 2.0f, this);
        if (FAILED(code)) {
            voice = nullptr;
            close();
            return *why = "no voice", false;
        }
        gain = 0;
        for (int i = 0; i < BUFFERS; i++) submit();
        return true;
    }

    bool isOpen() const { return voice != nullptr; }
    HRESULT lastError() const { return code; }
    bool lost() const { return broken; }
    void forgive() { broken = false; }

    // Once a frame while riding. VOLUME 0 to 1, BASS in dB.
    void set(float rpm, float load, float volume, float bass) {
        if (!voice) return;
        wantRpm = rpm;
        wantLoad = load;
        wantVolume = volume;
        wantBass = bass;
        heard = GetTickCount64();
        if (!running) running = SUCCEEDED(voice->Start());
        quiet = false;
    }

    // The starter motor and the engine catching, from the recording; it goes over into the running engine by itself.
    void start() { wantStart = true; }
    bool isStarting() const { return starting; }
    // The bike is already moving: goes over as soon as the engine has caught.
    void hurry() { wantHurry = true; }

    // COUNT pops from the exhaust, GAP ms apart, LEVEL 1 as loud as the engine pulling.
    void pop(int count, int gap, float level) {
        if (count <= 0) return;
        wantPopLevel = level;
        const int more = std::min(count, 255) << 16 | std::max(1, std::min(gap, 9999));
        int was = wantPops;  // one the sound's thread hasn't taken yet: its stop stays, and the longer burst
        while (!wantPops.compare_exchange_weak(was, (was & STOP_POPS) | std::max(was & ~STOP_POPS, more))) {}
    }
    // The ones left aren't played; a pop() after this is.
    void stopPops() { wantPops = STOP_POPS; }
    bool hasPops() const { return !popSound.empty(); }
    bool isPopping() const { return popping; }
    unsigned popsPlayed() const { return shots; }  // goes up with each pop, at most 40 ms before it is heard

    // Once a frame while not riding: fades out, then stops making sound.
    void rest() {
        if (!voice || !running) return;
        wantVolume = 0;
        if (!quiet) return;
        voice->Stop();
        running = false;
    }

    // Waits for OnBufferEnd to be over: not from DllMain.
    void close() {
        if (voice) voice->DestroyVoice();
        voice = nullptr;
        if (master) master->DestroyVoice();
        master = nullptr;
        if (engine) {
            engine->UnregisterForCallbacks(this);
            engine->Release();
        }
        engine = nullptr;
        if (com) CoDecrementMTAUsage(com);
        com = nullptr;
        running = false;
    }

    // close(), and gives back the memory of the recording: before the mod is unloaded.
    void forget() {
        close();
        delete player;
        player = nullptr;
        bank = Bank{};
        starter = std::vector<float>();
        starterAt = 0;
        pops.use(nullptr, 48000);
        popSound = std::vector<float>();
        wantPops = 0;
    }

private:
    static const int BUFFERS = 4, FRAMES = 480, STOP_POPS = 1 << 24;

    static bool resource(HMODULE module, int id, const void** data, size_t* size) {
        const HRSRC found = FindResourceW(module, MAKEINTRESOURCEW(id), MAKEINTRESOURCEW(10));  // RT_RCDATA
        const HGLOBAL loaded = found ? LoadResource(module, found) : nullptr;
        *data = loaded ? LockResource(loaded) : nullptr;
        *size = found ? SizeofResource(module, found) : 0;
        return *data && *size;
    }

    void submit() {
        float* out = buffers[turn];
        turn = (turn + 1) % BUFFERS;
        const bool stalled = GetTickCount64() - heard > 250;
        const float volume = stalled ? 0.0f : wantVolume.load(), rpm = wantRpm, load = wantLoad;
        tune(wantBass);
        if (wantStart.exchange(false)) {
            starterAt = 0;
            starterShare = 1;
            wantHurry = false;
        }
        const int asked = wantPops.exchange(0);
        if (asked & STOP_POPS) pops.stop();
        pops.burst((asked & ~STOP_POPS) >> 16, asked & 0xffff);
        const float popLevel = wantPopLevel;
        const bool leaving = wantHurry;
        for (int i = 0; i < FRAMES; i++) {
            gain += (volume - gain) * 0.0003f;
            push += (load - push) * 0.0006f;
            float x = player->next(rpm, load) * (0.80f + 0.35f * push);
            if (starterAt < starter.size() && starterShare > 0) {
                const size_t left = starter.size() - starterAt;
                if (leaving && static_cast<float>(starterAt) >= CRANK * static_cast<float>(bank.rate)) starterShare -= 5.0f / static_cast<float>(bank.rate);
                const float k = std::max(0.0f, std::min(starterShare, static_cast<float>(left) / (0.6f * static_cast<float>(bank.rate))));
                x = x * std::sqrt(1 - k) + starter[starterAt++] * 0.80f * std::sqrt(k);
            }
            x += pops.next() * popLevel;
            const float y = b0 * x + z1;  // the bass filter
            z1 = b1 * x - a1 * y + z2;
            z2 = b2 * x - a2 * y;
            out[i] = std::tanh(y * 1.5f) * 0.95f * gain;
        }
        if (volume <= 0 && gain < 0.0005f) {
            quiet = true;
            pops.stop();
            if (starterAt > static_cast<size_t>(bank.rate) / 10) starterAt = starter.size();  // cut short: not carried on later
        }
        popping = !pops.idle();
        shots = pops.played();
        starting = starterAt < starter.size() && starterShare > 0;
        XAUDIO2_BUFFER buffer{};
        buffer.AudioBytes = FRAMES * sizeof(float);
        buffer.pAudioData = reinterpret_cast<const BYTE*>(out);
        if (FAILED(voice->SubmitSourceBuffer(&buffer))) broken = true;
    }

    // A wide lift around 75 Hz.
    void tune(float db) {
        if (db == tuned) return;
        tuned = db;
        const float a = std::pow(10.0f, db / 40.0f), w = 2 * PI * 75 / static_cast<float>(bank.rate);
        const float al = std::sin(w) / (2 * 0.7f), c = std::cos(w), d = 1 + al / a;
        b0 = (1 + al * a) / d;
        b1 = a1 = -2 * c / d;
        b2 = (1 - al * a) / d;
        a2 = (1 - al / a) / d;
    }

    STDMETHOD_(void, OnBufferEnd)(void*) override { submit(); }
    STDMETHOD_(void, OnVoiceProcessingPassStart)(UINT32) override {}
    STDMETHOD_(void, OnVoiceProcessingPassEnd)() override {}
    STDMETHOD_(void, OnStreamEnd)() override {}
    STDMETHOD_(void, OnBufferStart)(void*) override {}
    STDMETHOD_(void, OnLoopEnd)(void*) override {}
    STDMETHOD_(void, OnVoiceError)(void*, HRESULT) override { broken = true; }
    STDMETHOD_(void, OnProcessingPassStart)() override {}
    STDMETHOD_(void, OnProcessingPassEnd)() override {}
    STDMETHOD_(void, OnCriticalError)(HRESULT) override { broken = true; }  // the speakers were unplugged, for one

    Bank bank;
    Player* player = nullptr;
    IXAudio2* engine = nullptr;
    IXAudio2MasteringVoice* master = nullptr;
    IXAudio2SourceVoice* voice = nullptr;
    bool running = false;
    HRESULT code = S_OK;
    CO_MTA_USAGE_COOKIE com = nullptr;

    std::atomic<float> wantRpm{960.0f}, wantLoad{0.0f}, wantVolume{0.0f}, wantBass{0.0f};
    std::atomic<ULONGLONG> heard{0};
    std::atomic<bool> quiet{false}, broken{false}, wantStart{false}, wantHurry{false}, starting{false}, popping{false};
    std::atomic<int> wantPops{0};  // count << 16 | gap, with STOP_POPS to end the ones left first
    std::atomic<float> wantPopLevel{1.0f};
    std::atomic<unsigned> shots{0};

    // Only the sound's thread, once the voice is running.
    float buffers[BUFFERS][FRAMES] = {};
    int turn = 0;
    std::vector<float> starter;
    size_t starterAt = 0;
    float starterShare = 0;
    std::vector<float> popSound;
    PopSound pops;
    float gain = 0, push = 0, tuned = 1000;
    float b0 = 1, b1 = 0, b2 = 0, a1 = 0, a2 = 0, z1 = 0, z2 = 0;
};

}  // namespace ronco
