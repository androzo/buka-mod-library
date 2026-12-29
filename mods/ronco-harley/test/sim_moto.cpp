// The SDK's simulator with a motorcycle that exists, a sound table and an engine that starts.
// The SDK's file is included as it is; the exports below are renamed in it and written again here.
// The bike is entity 99.
#define nativeCall simOldNativeCall
#define sim_select simOldSelect
#define getPadState simOldPadState
#define gameInView simOldInView
#include "vhsim.cpp"
#undef nativeCall
#undef sim_select
#undef getPadState
#undef gameInView

#include <algorithm>
#include "../src/mute.h"

static const uint64_t BIKE = 99, EXISTS = 0xD1F0E9882BD42914ull;

// The search takes real time: a little of it for each simulated frame.
static void frameTime() {
    static ULONGLONG last;
    if (last != static_cast<ULONGLONG>(g_now)) Sleep(1);
    last = static_cast<ULONGLONG>(g_now);
}

// With SIM_SOUND_TABLE, a made-up sound table: says when the bike's engine part changes.
static ULONGLONG g_emptied;  // when
static void soundTable() {
    static uint32_t* pairs;
    static uint32_t was = mute::WAS[mute::ENGINE_PART];
    if (!pairs) {
        char how[8] = "";
        if (!GetEnvironmentVariableA("SIM_SOUND_TABLE", how, sizeof how)) return;
        if (!strcmp(how, "none")) return frameTime();
        char* data = static_cast<char*>(VirtualAlloc(nullptr, 0xBA0000, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
        if (!data) return;
        memcpy(data + mute::CARD, mute::CARD_IS, sizeof mute::CARD_IS);
        memcpy(data + mute::SET, mute::SET_IS, sizeof mute::SET_IS);
        memcpy(data + mute::EMPTY, mute::EMPTY_IS, sizeof mute::EMPTY_IS);
        pairs = reinterpret_cast<uint32_t*>(data + mute::PAIRS);
        for (int i = 0; i < mute::PARTS; i++) { pairs[i * 2] = mute::NAMES[i]; pairs[i * 2 + 1] = mute::WAS[i]; }
    }
    const uint32_t now = pairs[mute::ENGINE_PART * 2 + 1], quiet = mute::WANT[mute::ENGINE_PART];
    if (now != was) note(now == quiet ? "engine part empty" : "engine part original");
    was = now;
    if (was != quiet) g_emptied = 0;
    else if (!g_emptied) g_emptied = static_cast<ULONGLONG>(g_now) + 1;
    frameTime();
}

// With SIM_SPACE the game is in view and Space is held every other second (=typing: in another program's window).
static SHORT WINAPI simKey(int key) {  // =gas: W instead
    char how[16] = "";
    GetEnvironmentVariableA("SIM_SPACE", how, sizeof how);
    return key == (strcmp(how, "gas") ? VK_SPACE : 'W') && static_cast<ULONGLONG>(g_now) / 1000 % 2 ? static_cast<SHORT>(0x8000) : static_cast<SHORT>(0);
}
static DWORD WINAPI simOwner(HWND, DWORD* pid) {
    char how[16] = "";
    GetEnvironmentVariableA("SIM_SPACE", how, sizeof how);
    if (pid) *pid = strcmp(how, "typing") ? GetCurrentProcessId() : 4;
    return 1;
}
// Points one of the plugin's own imports at a function of the simulator.
static void redirect(const char* name, void* to) {
    BYTE* const base = reinterpret_cast<BYTE*>(GetModuleHandleW(L"RoncoHarley.asi"));
    if (!base) return;
    const auto* nt = reinterpret_cast<IMAGE_NT_HEADERS*>(base + reinterpret_cast<IMAGE_DOS_HEADER*>(base)->e_lfanew);
    const DWORD at = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT].VirtualAddress;
    for (auto* d = reinterpret_cast<IMAGE_IMPORT_DESCRIPTOR*>(base + at); at && d->Name; d++) {
        const auto* names = reinterpret_cast<IMAGE_THUNK_DATA*>(base + d->OriginalFirstThunk);
        auto* calls = reinterpret_cast<IMAGE_THUNK_DATA*>(base + d->FirstThunk);
        for (; names->u1.AddressOfData; names++, calls++) {
            if (IMAGE_SNAP_BY_ORDINAL(names->u1.Ordinal)) continue;
            if (strcmp(reinterpret_cast<IMAGE_IMPORT_BY_NAME*>(base + names->u1.AddressOfData)->Name, name)) continue;
            DWORD old = 0;
            VirtualProtect(&calls->u1.Function, 8, PAGE_READWRITE, &old);
            calls->u1.Function = reinterpret_cast<ULONGLONG>(to);
            VirtualProtect(&calls->u1.Function, 8, old, &old);
        }
    }
}
VH_API BOOL gameInView() {
    if (!GetEnvironmentVariableA("SIM_SPACE", nullptr, 0)) return FALSE;
    static bool ready;
    if (!ready) {
        ready = true;
        redirect("GetAsyncKeyState", reinterpret_cast<void*>(simKey));
        redirect("GetWindowThreadProcessId", reinterpret_cast<void*>(simOwner));
    }
    return TRUE;
}
VH_API BOOL getPadState(VhPad* out) { *out = VhPad{}; return FALSE; }
// A list row goes to its next choice, as when the player steps it; the SDK's simulator doesn't.
extern "C" __declspec(dllexport) BOOL sim_select(const char* path) {
    for (size_t p = 0; p < g_pages.size(); p++)
        for (size_t i = 0; i < g_pages[p].items.size(); i++) {
            Item& it = g_pages[p].items[i];
            if (g_pages[p].title + "/" + it.label != path || it.item.kind != VH_ITEM_CHOICE) continue;
            const std::string choices = it.item.options ? it.item.options : "";
            it.item.value = (it.item.value + 1) % (static_cast<int>(std::count(choices.begin(), choices.end(), '\n')) + 1);
            note("choose \"" + std::string(path) + "\" " + std::to_string(it.item.value));
            if (it.item.callback) it.item.callback(static_cast<int>(p + 1), static_cast<int>(i + 1), it.item.value, it.item.ctx);
            return TRUE;
        }
    return simOldSelect(path);
}
VH_API uint64_t* nativeCall() {
    const uint64_t id = g_native, entity = g_args.empty() ? 0 : g_args[0];
    soundTable();
    uint64_t* result = simOldNativeCall();
    // The engine: running, or not with SIM_ENGINE=off, or only after a while with SIM_ENGINE=later.
    if (id == 0xD33613CFE552CF8Aull) {
        static int asked;
        char how[8] = "";
        GetEnvironmentVariableA("SIM_ENGINE", how, sizeof how);
        result[0] = !strcmp(how, "off") ? 0 : !strcmp(how, "later") ? ++asked > 20 : 1;
    }
    // With SIM_RIDE=after the player gets on the bike only once the game's engine is silent: a bike made afterwards.
    static const uint64_t RIDES = sim_native_id("IS_PED_IN_ANY_VEHICLE");
    if (id == RIDES && (!g_emptied || static_cast<ULONGLONG>(g_now) < g_emptied + 300) && GetEnvironmentVariableA("SIM_RIDE", nullptr, 0)) result[0] = 0;
    // With SIM_RIDE=twice, the same and then off for half a second and on again.
    char ride[8] = "";
    GetEnvironmentVariableA("SIM_RIDE", ride, sizeof ride);
    if (id == RIDES && !strcmp(ride, "twice") && g_emptied && static_cast<ULONGLONG>(g_now) > g_emptied + 1000 && static_cast<ULONGLONG>(g_now) < g_emptied + 1500) result[0] = 0;
    if (id == EXISTS && entity == BIKE) result[0] = 1;
    return result;
}
