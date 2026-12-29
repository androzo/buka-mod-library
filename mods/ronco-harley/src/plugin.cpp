// Ronco Harley (.asi) for GTA VI: the two add-on Harleys of this library, `heritage` and `stglide`, sound like the Harley of a
// GTA V sound package while the player rides them, in place of the engine the game gives them.
//
// Two front doors share the same functions:
//   - Kerosene (kerosene_addon_*): the one seen in the game (F4 > Addons).
//   - ViceHook (scriptMain): a fallback for when Kerosene isn't there, and what the simulator tests.
//
// Everything runs on fibers of the game's script thread, so the state below needs no locks.
//
// Based on V-Twin Cruiser and the gta6-mod-team template (GPL-3.0-or-later). ViceHook 0.27.0 SDK, Kerosene addon interface 1.3.
#include <algorithm>
#include <cstdio>
#include <vector>
#include "natives.h"
#include "kerosene_addon.h"
#include "gearbox.h"
#include "mute.h"
#include "ronco.h"

#define MOD_ID "buka.ronco-harley"  // never changes: Kerosene saves the settings under this name
#define MOD_NAME "Ronco Harley"
#define MOD_VERSION "1.3"
#define TAG "[RoncoHarley] "

struct Model {
    uint64_t key;   // tools/model_key.py of the name
    uint32_t hash;  // its joaat
};
static const Model MODELS[] = {
    {0x52CDF4C9A769EAE5ull, 0xDB0C8D26u},  // heritage
    {0xB734C6307B771AB4ull, 0x368FFD6Du},  // stglide
};

static HMODULE g_module;
static const KeroseneApiV1* g_kerosene;      // not null while Kerosene is running this mod
static bool g_roncoOn;                       // the engine sound; on when the mod starts
static int g_roncoVolume = 80;               // percent
static int g_roncoBass = 1;
static bool g_popsOn;                        // pops from the exhaust, only while the ronco is on
static ronco::PopChoice g_pops;
static int g_popVolume = 100;                // percent, of the ronco
static bool g_flamesOn = true;               // a flame from the exhaust with each pop
static int g_flameSize = 100;                // percent
static int g_flameKind;                      // of FLAMES
static bool g_popTest;                       // "Testar pops" was pressed
static bool g_muteOn = true;                 // silences the game's own engine, only while the ronco is on
static KeroItem g_roncoRow;

static void notice(const char* text) {
    if (g_kerosene) g_kerosene->notify(g_kerosene->context, text);
    else showNotification(text);
}

// The flags are the ones the game's own scripts pass.
static bool inAnyVehicle(Ped ped) { return PED::IS_PED_IN_ANY_VEHICLE(ped, FALSE, FALSE, TRUE) != FALSE; }

// The player's character, or none while there isn't one (a loading screen).
static Ped player() {
    const Ped me = PLAYER::PLAYER_PED_ID();
    return me.valid() && ENTITY::DOES_ENTITY_EXIST(me) ? me : Ped{};
}

// ---------- The engine sound ----------

static const char* const BASS_NAMES[] = {"Normal", "Encorpado", "Forte"};
static const float BASS_DB[] = {0, 5, 9};
static const int BASS_COUNT = 3;

static ronco::Speaker& g_speaker = *new ronco::Speaker;  // never destroyed: onUnload closes it
static ronco::Gearbox g_gearbox;
static ronco::Throttle g_throttle;
static ronco::PopRules g_popRules;
static Vehicle g_ridden;                     // the vehicle looked at last, and whether it is one of MODELS
static bool g_riddenSounds, g_driving;
static bool g_roncoFailed;                   // said once: not tried again until it is switched on again
static ULONGLONG g_roncoRetry;
static LONGLONG g_roncoClock;
static bool g_engineRuns, g_engineSeen;      // as the game says, for g_ridden; SEEN: it said yes at least once
static bool g_engineStood;                   // it was seen stopped with the player on it
static bool g_engineAssumed;                 // it moves but the game says no: taken as running until the player gets off
static ULONGLONG g_engineMoving;
static bool g_mounted;                       // the player has just taken the handlebars
static bool g_ignition;                      // the starter was played on this ride
static ULONGLONG g_stoodSince;               // when the engine was last seen to stop
static float g_heardThrottle;                // for the menu
static Vehicle g_left;                       // the last bike ridden, and whether its engine has been running ever since
static bool g_leftRunning;
static Vehicle g_told;                       // the bike the player was told to make again, since the ronco was switched on

static void setRonco(bool on) {
    if (on == g_roncoOn) return;
    g_roncoOn = on;
    g_roncoFailed = false;
    g_told = Vehicle{};
    g_ridden = Vehicle{};
    logLine(on ? TAG "ronco on" : TAG "ronco off");
}

// The model as the game gives it: GET_ENTITY_MODEL's wrapper keeps only 32 of its bits.
static uint64_t modelOf(Vehicle vehicle) { return vh::invoke<uint64_t>(0x6DEF2C9A2589560Cull, vehicle); }

static bool isHarley(uint64_t model) {
    for (const Model& m : MODELS)
        if (model == m.key || model == m.hash) return true;
    return false;
}

static bool isOurs(Vehicle vehicle) {
    const uint64_t model = modelOf(vehicle);
    const bool yes = isHarley(model);
    char text[100];
    snprintf(text, sizeof text, TAG "riding model %016llX: %s", static_cast<unsigned long long>(model), yes ? "ronco" : "no ronco");
    logLine(text);
    return yes;
}

// The native has no name: it sits among the GET_IS_VEHICLE_... ones and half of its uses in the game's scripts are right
// beside SET_VEHICLE_ENGINE_ON (notebook/functions.md).
static bool gameSaysRunning(Vehicle bike) { return vh::invoke<BOOL>(0xD33613CFE552CF8Aull, bike) != FALSE; }

// The bike whose engine should be heard: one of MODELS with the player at the handlebars.
static Vehicle roncoBike() {
    const Ped me = player();
    if (!me.valid() || !inAnyVehicle(me)) {
        g_ridden = Vehicle{};
        g_driving = false;
        if (g_leftRunning && (!ENTITY::DOES_ENTITY_EXIST(g_left) || !gameSaysRunning(g_left))) g_leftRunning = false;
        return Vehicle{};
    }
    const Vehicle now = PED::GET_VEHICLE_PED_IS_USING(me, FALSE);
    if (!now.valid() || !ENTITY::DOES_ENTITY_EXIST(now)) return Vehicle{};
    if (now != g_ridden) {
        g_ridden = now;
        g_riddenSounds = isOurs(now);
        g_driving = false;
        g_engineRuns = g_engineSeen = g_engineAssumed = g_engineStood = false;
        g_engineMoving = 0;
        g_ignition = false;
        g_mounted = false;
    }
    if (!g_riddenSounds) return Vehicle{};
    const bool driving = VEHICLE::GET_PED_IN_VEHICLE_SEAT(now, -1) == me;
    if (driving != g_driving) logLine(driving ? TAG "at the handlebars" : TAG "not at the handlebars");
    g_mounted = driving && (g_mounted || !g_driving);
    g_driving = driving;
    return driving ? now : Vehicle{};
}

static bool speakerReady() {
    if (g_roncoFailed) return false;
    if (g_speaker.lost()) {  // the device went away: once, a little later, on whatever there is now
        g_speaker.close();
        g_roncoRetry = GetTickCount64() + 2000;
        logLine(TAG "ronco: the sound device went away");
        g_speaker.forgive();
    }
    if (GetTickCount64() < g_roncoRetry) return false;
    if (g_speaker.isOpen()) return true;
    const char* why = "";
    if (g_speaker.open(g_module, &why)) {
        logLine(TAG "ronco: sound ready");
        return true;
    }
    g_roncoFailed = true;
    char text[120];
    snprintf(text, sizeof text, TAG "ronco: %s (%08lX)", why, static_cast<unsigned long>(g_speaker.lastError()));
    logLine(text);
    notice("Ronco Harley: não consegui tocar o ronco neste PC");
    return false;
}

static bool g_silenced;
static std::vector<Vehicle> g_loud, g_silent;  // the vehicles made before the last silencing, and while it lasted

static bool isIn(const std::vector<Vehicle>& list, Vehicle vehicle) {
    return std::find(list.begin(), list.end(), vehicle) != list.end();
}

// Whether this bike was made without the game's engine sound.
static bool isSilent(Vehicle bike) { return g_silenced ? !isIn(g_loud, bike) : isIn(g_silent, bike); }

// Whether the bike's engine should be heard: it runs. In case the native means something else, a moving bike counts as running too: at once if it never said yes, else after 2 seconds.
static bool engineRuns(Vehicle bike, float speed) {
    const bool runs = gameSaysRunning(bike);
    g_engineSeen = g_engineSeen || runs;
    if (runs || speed < 5) g_engineMoving = 0;
    else if (!g_engineMoving) g_engineMoving = GetTickCount64();
    if (g_engineMoving && (!g_engineSeen || GetTickCount64() - g_engineMoving > 2000)) g_engineAssumed = true;
    const bool now = runs || g_engineAssumed;
    if (now != g_engineRuns) logLine(runs ? TAG "engine running" : now ? TAG "engine taken as running" : TAG "engine stopped");
    // The game's starter goes silent with its engine: the recording's takes its place, only once the game says the engine
    // has started. The first start of a ride counts at once; a later one if it stood a moment, for one missed answer not to.
    // One already running as the player sits down gets it too, unless it was left running or moves.
    const ULONGLONG time = GetTickCount64();
    const bool leftOn = g_mounted && runs && g_leftRunning && g_left == bike;
    if (leftOn) logLine(TAG "no starter: the engine was left running");
    const bool started = g_engineStood ? !g_ignition || time - g_stoodSince > 250 : g_mounted && !leftOn && speed < 3;
    if (runs && started && isSilent(bike)) {
        g_speaker.start();
        g_ignition = true;
        logLine(TAG "starter");
    }
    g_mounted = false;
    g_left = bike;
    g_leftRunning = runs;
    if (!now && !g_engineStood) g_stoodSince = time;
    g_engineStood = !now;
    g_engineRuns = now;
    return now;
}

// The flame: one of the game's own exhaust effects on the bike's exhaust bones, so it points where the pipe does.
static const uint32_t FLAME_PACK = 0x8D7EEA35u;  // veh_core, the file that holds both
static const uint32_t FLAMES[] = {0x2EF70754u, 0x7B79AE0Au};  // veh_exhaust_backfire, veh_exhaust_quickshift
static const uint32_t PIPES[] = {0x80116E55u, 0xB5A13FD0u};  // exhaust, exhaust_2
static unsigned g_flamed;       // the pops that have had theirs
static ULONGLONG g_flamePackWhen;  // the last time it was asked for
static bool g_flamePackAsked;   // by this mod: given back when it stops

static bool flameReady() {
    if (STREAMING::HAS_NAMED_PTFX_ASSET_LOADED(FLAME_PACK)) return true;
    if (!g_flamePackAsked || GetTickCount64() - g_flamePackWhen > 5000) {  // again if the game drops it later
        STREAMING::REQUEST_NAMED_PTFX_ASSET(FLAME_PACK);
        if (!g_flamePackAsked) logLine(TAG "flame: loading the effect");
        g_flamePackAsked = true;
        g_flamePackWhen = GetTickCount64();
    }
    return false;
}

static void dropFlamePack() {
    if (g_flamePackAsked) STREAMING::REMOVE_NAMED_PTFX_ASSET(FLAME_PACK);
    g_flamePackAsked = false;
}

// Once a frame on the bike, after the sound was told what to do.
static void updateFlames(Vehicle bike) {
    const unsigned played = g_speaker.popsPlayed();
    const bool fresh = played != g_flamed;
    g_flamed = played;
    if (!g_flamesOn || (!g_popsOn && !fresh) || !flameReady() || !fresh) return;
    int pipes = 0, answer = 0, first = -1;
    for (const uint32_t name : PIPES) {
        const int bone = ENTITY::GET_ENTITY_BONE_INDEX_BY_NAME(bike, static_cast<int>(name));
        if (bone < 0) continue;
        if (!pipes++) first = bone;
        // START_PARTICLE_FX_NON_LOOPED_ON_ENTITY_BONE: effect, entity, bone, offset, rotation, size, and what the game's scripts pass
        GRAPHICS::USE_PARTICLE_FX_ASSET(static_cast<int>(FLAME_PACK));
        // In the game it answers 0
        answer = vh::invoke<int>(0x57CE79C1E5D77DA6ull, static_cast<int>(FLAMES[g_flameKind]), bike, bone, Vector3{}, Vector3{},
                            static_cast<float>(g_flameSize) / 100.0f, FALSE, FALSE, FALSE, TRUE, 0);
    }
    static int told = -1;
    const int state = pipes * 2 + (answer != 0);
    if (state != told) {
        char line[120];
        snprintf(line, sizeof line, TAG "flame: %d exhausts, first bone %d, the game answers %d", pipes, first, answer);
        logLine(line);
        told = state;
    }
}

// Once a frame, from the script loop, with or without Kerosene.
static void updateRonco() {
    const Vehicle bike = g_roncoOn ? roncoBike() : Vehicle{};
    const float speed = bike.valid() ? ENTITY::GET_ENTITY_SPEED(bike) : 0;
    if (!bike.valid() || !speakerReady() || !engineRuns(bike, speed)) {
        g_speaker.rest();
        g_gearbox.reset();
        g_throttle.rest();
        g_popRules.reset();
        g_popTest = false;
        g_flamed = g_speaker.popsPlayed();  // the ones that fade out now get no flame on the next ride
        g_roncoClock = 0;
        return;
    }
    LARGE_INTEGER now, second;
    QueryPerformanceCounter(&now);
    QueryPerformanceFrequency(&second);
    float dt = 0;
    if (g_roncoClock) dt = static_cast<float>(now.QuadPart - g_roncoClock) / static_cast<float>(second.QuadPart);
    if (speed > 3) g_speaker.hurry();
    g_roncoClock = now.QuadPart;

    const bool front = gameInView() != FALSE;
    float pedal = 0;
    VhPad pad{};
    if (getPadState(&pad)) pedal = static_cast<float>(pad.rightTrigger) / 255.0f;
    if (front && (GetAsyncKeyState('W') & 0x8000)) pedal = 1;
    const float throttle = g_throttle.step(dt, speed, pedal);
    g_heardThrottle = throttle;
    const float rpm = g_gearbox.step(dt, speed, throttle);
    g_speaker.set(rpm, g_gearbox.load(throttle), front ? static_cast<float>(g_roncoVolume) / 100.0f : 0.0f, BASS_DB[g_roncoBass]);

    const int play = g_popRules.step(dt, throttle, rpm, g_gearbox.shifts(), g_gearbox.gearNow(), g_gearbox.shiftRpm(), g_pops);
    const float level = ronco::POP_LEVEL * static_cast<float>(g_popVolume) / 100.0f;
    if (g_popTest) {
        g_speaker.pop(4, g_pops.gap, level);
        logLine(g_speaker.hasPops() ? TAG "pops: test" : TAG "pops: none in this mod");
    } else if (g_popsOn) {
        if (g_popRules.stops()) g_speaker.stopPops();
        g_speaker.pop(play, g_pops.gap, level);
        static bool told;
        if (play > 0 && !told) logLine(TAG "pops: the first of the ride");
        told = told || play > 0;
    }
    g_popTest = false;
    updateFlames(bike);
}

// The game's own engine, silent while the ronco is on. A bike made before the change keeps its sound.
static mute::Engine& g_engine = *new mute::Engine;  // never destroyed: onUnload restores it

static Vehicle vehicleInUse() {
    const Ped me = player();
    if (!me.valid() || !inAnyVehicle(me)) return Vehicle{};
    const Vehicle now = PED::GET_VEHICLE_PED_IS_USING(me, FALSE);
    return now.valid() && ENTITY::DOES_ENTITY_EXIST(now) ? now : Vehicle{};
}

// The vehicles there are now that aren't in OTHERS.
static std::vector<Vehicle> vehiclesNotIn(const std::vector<Vehicle>& others) {
    static Entity all[1024];
    const int count = std::min(worldGetAll(VH_WORLD_VEHICLES, all, 1024), 1024);
    std::vector<Vehicle> list;
    for (int i = 0; i < count; i++)
        if (!isIn(others, all[i])) list.push_back(all[i]);
    for (Vehicle one : {vehicleInUse()})  // in case the game's list can't be read
        if (one.valid() && !isIn(others, one) && !isIn(list, one)) list.push_back(one);
    return list;
}

static void updateMute() {
    size_t imageSize = 0;
    if (!g_engine.image) g_engine.image = reinterpret_cast<uint64_t>(getGameImage(&imageSize));
    const mute::Event what = g_engine.update(g_roncoOn && g_muteOn && !g_roncoFailed);
    if (what != mute::NONE) {
        static const char* const SAID[] = {"", "looking for the sound table", "sound table not found", "silenced", "back", "the sound table changed"};
        char text[100];
        snprintf(text, sizeof text, TAG "original engine: %s, %d vehicles about", SAID[what], static_cast<int>(vehiclesNotIn({}).size()));
        logLine(text);
    }
    if (what == mute::SILENCED && !g_silenced) {
        g_silenced = true;
        g_loud = vehiclesNotIn(g_silent);
    } else if (what == mute::RESTORED && g_silenced) {
        g_silenced = false;
        g_silent = vehiclesNotIn(g_loud);
        const Vehicle now = vehicleInUse();
        if (now.valid() && isIn(g_silent, now) && isHarley(modelOf(now)))
            notice("Ronco Harley: crie a moto de novo para o som original voltar");
    }
    if (what == mute::CHANGED && g_silenced) {  // the game's new table has the original engine
        g_silenced = false;
        g_silent = vehiclesNotIn(g_loud);
    }
    // g_ridden: what updateRonco has just looked at
    if (g_silenced && g_ridden.valid() && g_riddenSounds && g_ridden != g_told && isIn(g_loud, g_ridden)) {
        g_told = g_ridden;
        notice("Ronco Harley: crie a moto de novo para tirar o som original");
    }
}

// The one cleanup: safe to call twice, and never waits. The script loop fades the sound out and puts the engine back.
static void cleanUp() {
    setRonco(false);
    dropFlamePack();
}

// ---------- Door 1: Kerosene ----------
// These return at once.

static void KEROSENE_CALL onRonco(void*, int32_t v) { setRonco(v != 0); }
// What the bike being ridden does with the game's own engine sound.
static void KEROSENE_CALL soundOfBike(void*, char* out, uint32_t cap) {
    const Vehicle bike = vehicleInUse();
    if (!bike.valid() || !isHarley(modelOf(bike))) {
        snprintf(out, cap, "suba na moto");
        return;
    }
    const bool silent = isSilent(bike);
    snprintf(out, cap, "%s%s", silent ? "mudo" : "toca", silent == g_silenced ? "" : " (crie outra moto)");
}
// So the player can see whether the throttle is read and pops are played.
static void KEROSENE_CALL popsOfRide(void*, char* out, uint32_t cap) {
    if (!g_engineRuns || !g_ridden.valid()) snprintf(out, cap, "suba na moto e ligue");
    else snprintf(out, cap, "%u tocados, acelerador %d%%", g_speaker.popsPlayed(), static_cast<int>(g_heardThrottle * 100 + 0.5f));
}
static void KEROSENE_CALL onMute(void*, int32_t v) { g_muteOn = v != 0; }
static void KEROSENE_CALL onPops(void*, int32_t v) {
    g_popsOn = v != 0;
    if (!v) g_speaker.stopPops();
}
static const char* const FLAME_NAMES[] = {"Estouro", "Clarão curto"};
static void KEROSENE_CALL onFlames(void*, int32_t v) { g_flamesOn = v != 0; }
static void KEROSENE_CALL onFlameKind(void*, int32_t v) { if (v == 0 || v == 1) g_flameKind = v; }
static void KEROSENE_CALL onPopTest(void*) { g_popTest = true; }
struct PopRow { const char* name; const char* text; int* value; int start, min, max, step; const char* format; };
static const PopRow POP_ROWS[] = {
    {"Pops ao subir marcha", "Quantos estouros quando a marcha sobe acelerando. Zero desliga.", &g_pops.up, 1, 0, 6, 1, "%d"},
    {"Pops ao reduzir marcha", "Quantos estouros quando a marcha desce. Zero desliga.", &g_pops.down, 2, 0, 6, 1, "%d"},
    {"Pops ao soltar o acelerador", "Até quantos estouros. Acelerar de novo interrompe. Zero desliga.", &g_pops.lift, 5, 0, 12, 1, "%d"},
    {"Volume dos pops", "Em relação ao ronco.", &g_popVolume, 100, 10, 120, 10, "%d%%"},
    {"Intervalo entre pops", "Menor: mais rápidos. O intervalo varia um pouco, como numa moto real.", &g_pops.gap, 90, 40, 300, 10, "%d ms"},
    {"Tamanho do fogo", "Em relação ao fogo normal do jogo.", &g_flameSize, 100, 50, 300, 10, "%d%%"},
    {"Giro mínimo dos pops", "Abaixo deste giro não há estouros.", &g_pops.least, 1800, 1000, 3400, 100, "%d rpm"},
};
static void KEROSENE_CALL onPopValue(void* row, int32_t v) {
    const PopRow& r = *static_cast<const PopRow*>(row);
    if (v >= r.min && v <= r.max) *r.value = v;
}
static void KEROSENE_CALL onRoncoVolume(void*, int32_t v) { if (v >= 0 && v <= 100) g_roncoVolume = v; }
static void KEROSENE_CALL onRoncoBass(void*, int32_t v) { if (v >= 0 && v < BASS_COUNT) g_roncoBass = v; }
static void KEROSENE_CALL onEffectsOff(void*, const KeroEventV1*) {
    setRonco(false);
    if (g_kerosene) g_kerosene->item_set_toggle(g_kerosene->context, g_roncoRow, 0);
}

KEROSENE_ADDON_MANIFEST(MOD_ID, MOD_NAME, MOD_VERSION, 3);

extern "C" {
KEROSENE_EXPORT int32_t KEROSENE_CALL kerosene_addon_info(KeroseneAddonInfoV1* out) {
    out->abi_major = KEROSENE_ADDON_ABI_MAJOR;
    out->abi_minor = 3;
    snprintf(out->id, sizeof out->id, "%s", MOD_ID);
    snprintf(out->name, sizeof out->name, "%s", MOD_NAME);
    snprintf(out->version, sizeof out->version, "%s", MOD_VERSION);
    return KEROSENE_OK;
}

KEROSENE_EXPORT int32_t KEROSENE_CALL kerosene_addon_init(const KeroseneApiV1* api) {
    if (api->abi_major != KEROSENE_ADDON_ABI_MAJOR) return KEROSENE_UNSUPPORTED_ABI;
    void* c = api->context;
    // The rows below start at these values; the saved ones arrive through the callbacks on the next tick.
    g_roncoVolume = 80;
    g_roncoBass = 1;
    g_muteOn = true;
    g_popsOn = false;
    g_flamesOn = true;
    g_flameKind = 0;
    for (const PopRow& r : POP_ROWS) *r.value = r.start;
    setRonco(true);

    const KeroMenu page = api->menu_create(c, MOD_NAME);
    g_roncoRow = api->add_toggle(c, page, "Ronco Harley", "Na Heritage e na Street Glide, quando você pilota.", 1, onRonco, nullptr);
    api->item_set_saved(c, g_roncoRow, 1);
    api->item_set_saved(c, api->add_toggle(c, page, "Calar motor original",
                                           "Com o Ronco Harley ligado, tira o motor do jogo das motos criadas depois.", 1, onMute, nullptr), 1);
    api->add_info(c, page, "Som original desta moto", "Cada moto fica com o som que tinha ao ser criada. Para trocar, crie outra.",
                  soundOfBike, nullptr);
    api->item_set_saved(c, api->add_int(c, page, "Volume do ronco", "O volume do jogo não muda este som.",
                                        g_roncoVolume, 0, 100, 5, "%d%%", onRoncoVolume, nullptr), 1);
    api->item_set_saved(c, api->add_list(c, page, "Grave", "Quanto mais forte, mais encorpado.", BASS_NAMES,
                                         static_cast<uint32_t>(BASS_COUNT), g_roncoBass, onRoncoBass, nullptr), 1);

    api->add_header(c, page, "Pops no escapamento");
    api->item_set_saved(c, api->add_toggle(c, page, "Pops", "Estouros do mesmo pacote de som. Precisa do Ronco Harley ligado.", 0, onPops, nullptr), 1);
    for (const PopRow& r : POP_ROWS)
        api->item_set_saved(c, api->add_int(c, page, r.name, r.text, r.start, r.min, r.max, r.step, r.format, onPopValue,
                                            const_cast<PopRow*>(&r)), 1);
    api->item_set_saved(c, api->add_toggle(c, page, "Fogo nos pops", "Uma chama no escapamento a cada estouro.", 1, onFlames, nullptr), 1);
    api->item_set_saved(c, api->add_list(c, page, "Tipo de fogo", "Os dois são efeitos do próprio jogo.", FLAME_NAMES, 2, 0, onFlameKind, nullptr), 1);
    api->add_info(c, page, "Contador de pops", "Quantos já tocaram e quanto o mod lê do acelerador.", popsOfRide, nullptr);
    api->add_action(c, page, "Testar pops", "Toca quatro estouros. Suba na moto e ligue o motor antes.", onPopTest, nullptr);

    api->subscribe(c, KEROSENE_EVENT_EFFECTS_OFF, onEffectsOff, nullptr);
    g_kerosene = api;
    logLine(TAG "page made in the Kerosene menu");
    return KEROSENE_OK;
}

KEROSENE_EXPORT void KEROSENE_CALL kerosene_addon_shutdown(void) {
    cleanUp();
    g_kerosene = nullptr;
}
}

// ---------- Door 2: ViceHook ----------
// Labels here are plain ASCII so the simulator's command line can name them.

static void onPageRonco(int, int, int v, void*) { onRonco(nullptr, v); }
static void onPageMute(int, int, int v, void*) { onMute(nullptr, v); }
static void onPageRoncoVolume(int, int, int v, void*) { onRoncoVolume(nullptr, v); }
static void onPagePops(int, int, int v, void*) { onPops(nullptr, v); }
static void onPagePopTest(int, int, int, void*) { onPopTest(nullptr); }
static void onPageRoncoBass(int, int, int v, void*) { onRoncoBass(nullptr, v); }

static void addRow(int page, int kind, const char* label, VhMenuCallback fn, void* ctx = nullptr, int value = 0,
                   int min = 0, int max = 0, int step = 0, const char* options = nullptr) {
    VhMenuItem row{sizeof(VhMenuItem)};
    row.kind = kind;
    row.label = label;
    row.options = options;
    row.value = value;
    row.min = min;
    row.max = max;
    row.step = step;
    row.callback = fn;
    row.ctx = ctx;
    menuItemAdd(page, &row);
}

static void scriptMain() {
    setRonco(true);
    const int page = menuPageAdd(g_module, MOD_NAME);
    addRow(page, VH_ITEM_TOGGLE, "Ronco", onPageRonco, nullptr, 1);
    addRow(page, VH_ITEM_TOGGLE, "Calar motor original", onPageMute, nullptr, 1);
    addRow(page, VH_ITEM_SLIDER, "Volume do ronco (%)", onPageRoncoVolume, nullptr, g_roncoVolume, 0, 100, 5);
    addRow(page, VH_ITEM_CHOICE, "Grave", onPageRoncoBass, nullptr, g_roncoBass, 0, 0, 0, "Normal\nEncorpado\nForte");
    addRow(page, VH_ITEM_TOGGLE, "Pops", onPagePops);
    addRow(page, VH_ITEM_ACTION, "Testar pops", onPagePopTest);
    logLine(TAG "loaded");
    for (;;) {
        updateRonco();
        updateMute();
        WAIT(0);
    }
}

// Just before a reload. Kerosene may be going away too, so its functions aren't used here.
static void onUnload() {
    cleanUp();
    g_engine.restore();
    g_speaker.forget();
    g_kerosene = nullptr;
}

BOOL APIENTRY DllMain(HMODULE module, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        g_module = module;
        scriptRegister(module, scriptMain);
        unloadHandlerRegister(module, onUnload);
    } else if (reason == DLL_PROCESS_DETACH) {
        scriptUnregister(module);
    }
    return TRUE;
}
