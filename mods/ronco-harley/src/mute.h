// Silences the engine the game gives to a motorcycle without a sound of its own, such as an add-on one: the game picks its
// own spare sound for it (vehicle sound 5DEAA6B8, with the Sanchez's engine), which no vehicle of the game uses. In
// the game's sound table that spare sound becomes the Sovereign 107's, without the engine: horn, brakes, wheels and so on. 19
// words in memory, put back by restore(); no file changes, and the Sovereign 107 itself isn't touched. Build 1.0.2.1.
// A bike keeps the sounds it was made with, so this is heard on bikes made afterwards.
//
// Threads: everything is called from the script thread. The search for the table runs on its own thread, only reads, and
// leaves alone the pages that aren't in RAM. Nothing is written unless everything around the words is as expected.
#pragma once
#include <windows.h>
#include <psapi.h>

#include <algorithm>
#include <atomic>
#include <cstdint>
#include <cstring>
#include <vector>

#include "som_reserva.h"  // made by preparar.py: where things are, and what they are

namespace mute {

inline bool readAt(uint64_t at, void* out, size_t size) {
    SIZE_T got = 0;
    return ReadProcessMemory(GetCurrentProcess(), reinterpret_cast<const void*>(at), out, size, &got) && got == size;
}

template <size_t N>
bool matches(uint64_t at, const uint32_t (&wanted)[N]) {
    uint32_t w[N];
    return readAt(at, w, sizeof w) && std::equal(w, w + N, wanted);
}

enum State { ORIGINAL, QUIET, MIXED };  // MIXED: some words are the game's and some are this mod's

const uint32_t PAIRS = SET + 8;  // a name and a reference for each part

// Whether the table's data is at DATA; NOW is what the spare sound is like.
inline bool isTable(uint64_t data, State* now) {
    uint32_t pairs[PARTS * 2];
    if (!matches(data + CARD, CARD_IS) || !matches(data + SET, SET_IS) || !matches(data + EMPTY, EMPTY_IS) ||
        !readAt(data + PAIRS, pairs, sizeof pairs))
        return false;
    bool was = true, want = true;
    for (int i = 0; i < PARTS; i++) {
        const uint32_t id = pairs[i * 2 + 1];
        if (pairs[i * 2] != NAMES[i] || (id != WAS[i] && id != WANT[i])) return false;
        was = was && id == WAS[i];
        want = want && id == WANT[i];
    }
    for (const uint64_t at : {data + PAIRS, data + PAIRS + sizeof pairs - 1}) {
        // Not VirtualQuery: it goes through the whole region, near 1 GB in the game, and takes 30 ms.
        PSAPI_WORKING_SET_EX_INFORMATION page{};  // in RAM: it has just been read
        page.VirtualAddress = reinterpret_cast<void*>(at);
        if (!K32QueryWorkingSetEx(GetCurrentProcess(), &page, sizeof page) || !page.VirtualAttributes.Valid ||
            page.VirtualAttributes.Win32Protection != PAGE_READWRITE)
            return false;
    }
    *now = was ? ORIGINAL : want ? QUIET : MIXED;
    return true;
}

// Where the game's own code looks for its sound tables: GETTER (build 1.0.2.1) gives the list of them. The answer comes at once,
// so the engine is silent before the first bike is made. 0 when the code isn't as expected or the table isn't loaded yet.
const uint32_t GETTER = 0x4DDB100;

inline uint64_t ask(uint64_t image) {
    uint8_t code[15];
    const uint8_t starts[] = {0x48, 0x63, 0xC1, 0x48, 0x8D, 0x15}, ends[] = {0x48, 0x8B, 0x04, 0xC2, 0xC3};
    if (!image || !readAt(image + GETTER, code, sizeof code) || !std::equal(starts, starts + 6, code) || !std::equal(ends, ends + 5, code + 10))
        return 0;
    int32_t away;
    memcpy(&away, code + 6, 4);
    uint64_t manager = 0, list = 0;
    uint16_t count = 0;
    if (!readAt(image + GETTER + 10 + static_cast<int64_t>(away), &manager, 8) || !manager || !readAt(manager + 0x58, &list, 8) ||
        !readAt(manager + 0x60, &count, 2) || !list || count > 256)
        return 0;
    for (int i = 0; i < count; i++) {
        uint64_t data = 0;
        State now;
        if (readAt(list + i * 0xF8ull + 0x10, &data, 8) && data && isTable(data, &now)) return data;
    }
    return 0;
}

// The address of the table's data, or 0. The slow way, for when ask() can't: goes through the game's memory.
inline uint64_t find(const std::atomic<bool>& stop) {
    const size_t PAGE = 4096, CHUNK = 1 << 20;
    uint32_t* buffer = static_cast<uint32_t*>(VirtualAlloc(nullptr, CHUNK, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
    PSAPI_WORKING_SET_EX_INFORMATION* pages = static_cast<PSAPI_WORKING_SET_EX_INFORMATION*>(
        VirtualAlloc(nullptr, CHUNK / PAGE * sizeof(PSAPI_WORKING_SET_EX_INFORMATION), MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
    uint64_t found = 0, at = 0x10000, sincePause = 0;
    MEMORY_BASIC_INFORMATION info;
    while (buffer && pages && !found && !stop && VirtualQuery(reinterpret_cast<const void*>(at), &info, sizeof info)) {
        const uint64_t from = reinterpret_cast<uint64_t>(info.BaseAddress), to = from + info.RegionSize;
        if (info.State == MEM_COMMIT && info.Type == MEM_PRIVATE && info.Protect == PAGE_READWRITE &&
            from != reinterpret_cast<uint64_t>(buffer)) {
            // a page of overlap, so nothing is cut in two
            for (uint64_t p = from; p < to && !found && !stop; p += CHUNK - PAGE) {
                const size_t count = static_cast<size_t>(std::min<uint64_t>(to - p, CHUNK) / PAGE);
                for (size_t i = 0; i < count; i++) pages[i].VirtualAddress = reinterpret_cast<void*>(p + i * PAGE);
                const bool known = K32QueryWorkingSetEx(GetCurrentProcess(), pages, static_cast<DWORD>(count * sizeof pages[0])) != FALSE;
                for (size_t i = 0; known && i < count && !found;) {
                    size_t end = i;
                    while (end < count && pages[end].VirtualAttributes.Valid) end++;
                    if (end == i) {
                        i++;
                        continue;
                    }
                    const uint64_t start = p + i * PAGE;
                    const size_t words = (end - i) * PAGE / 4;
                    if (readAt(start, buffer, words * 4)) {
                        for (size_t k = 0; k + 3 < words && !found; k++) {
                            if (buffer[k + 2] != CARD_IS[2] || buffer[k] != CARD_IS[0] || buffer[k + 1] != CARD_IS[1]) continue;
                            const uint64_t card = start + k * 4;
                            State now;
                            if (card > CARD + 0x10000ull && isTable(card - CARD, &now)) found = card - CARD;
                        }
                    }
                    sincePause += words * 4;
                    i = end;
                }
                if (sincePause >= 32 << 20) {  // leaves room for the game
                    sincePause = 0;
                    Sleep(1);
                }
                if (to - p <= CHUNK) break;
            }
        }
        if (to <= at) break;
        at = to;
    }
    if (buffer) VirtualFree(buffer, 0, MEM_RELEASE);
    if (pages) VirtualFree(pages, 0, MEM_RELEASE);
    return found;
}

enum Event { NONE, LOOKING, NOT_FOUND, SILENCED, RESTORED, CHANGED };  // CHANGED: the table isn't as expected any more

class Engine {
public:
    uint64_t image = 0;         // where the game is in memory, for ask()
    ULONGLONG patience = 5000;  // ms of asking in vain before the search starts

    // Once a frame. Says what has just happened.
    Event update(bool silent) {
        const ULONGLONG now = GetTickCount64();
        if (!data && !stop && image && (silent || owed)) {  // goes on during the search: the game may load the table meanwhile
            if (!waiting) waiting = now;
            if (now >= nextAsk) {
                nextAsk = now + 50;
                data = ask(image);
                if (data) next = waiting = 0;
            }
            if (!data && !thread && now - waiting < patience) return NONE;
        }
        if (thread) {
            if (WaitForSingleObject(thread, 0) == WAIT_OBJECT_0) {
                CloseHandle(thread);
                thread = nullptr;
                if (!data) {
                    data = found;
                    next = data ? 0 : now + 15000;
                    if (!data) return NOT_FOUND;
                }
            } else if (!data) {
                return NONE;
            }
        }
        if (silent != asked) tries = 0;
        asked = silent;
        if (!data) {
            if ((!silent && !owed) || tries >= 12 || now < next) return NONE;
            tries++;
            return start() ? LOOKING : NONE;
        }
        if (now < next && (silent == applied || failed)) return NONE;
        next = now + 200;  // looks now and then, in case the game loads the table again
        State is;
        if (!isTable(data, &is)) {
            data = 0;
            owed = owed || applied;
            applied = false;
            next = nextAsk = waiting = 0;  // asked for again at the next frame
            return CHANGED;
        }
        if (silent == applied && is == (silent ? QUIET : ORIGINAL)) {
            const bool settled = owed;  // the table found again has the original engine already
            owed = false;
            return settled ? RESTORED : NONE;
        }
        failed = !write(silent);
        if (failed) return NONE;
        owed = false;
        applied = silent;
        return silent ? SILENCED : RESTORED;
    }

    // Before the mod is unloaded: ends the search and puts the engine back. Not from DllMain.
    void restore() {
        stop = true;
        if (thread) {
            SetThreadPriority(thread, THREAD_PRIORITY_ABOVE_NORMAL);
            WaitForSingleObject(thread, INFINITE);
            CloseHandle(thread);
            thread = nullptr;
        }
        State is;
        if (data && isTable(data, &is) && is != ORIGINAL) write(false);
        data = 0;
        applied = false;
    }

private:
    bool write(bool silent) {
        bool all = true;
        for (int i = 0; i < PARTS; i++) {
            if (WAS[i] == WANT[i]) continue;
            const uint32_t id = silent ? WANT[i] : WAS[i];
            SIZE_T done = 0;
            all = WriteProcessMemory(GetCurrentProcess(), reinterpret_cast<void*>(data + PAIRS + i * 8 + 4), &id, sizeof id, &done) &&
                  done == sizeof id && all;
        }
        return all;
    }

    static DWORD WINAPI work(LPVOID self) {
        Engine& e = *static_cast<Engine*>(self);
        const HMODULE held = e.held;
        SetThreadPriority(GetCurrentThread(), THREAD_PRIORITY_LOWEST);
        e.found = find(e.stop);
        FreeLibraryAndExitThread(held, 0);
    }

    // The thread holds the mod in memory until it ends, whatever happens to the mod meanwhile.
    bool start() {
        if (stop || !GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS, reinterpret_cast<LPCWSTR>(&work), &held))
            return false;
        found = 0;
        thread = CreateThread(nullptr, 0, work, this, 0, nullptr);
        if (!thread) FreeLibrary(held);
        return thread != nullptr;
    }

    uint64_t data = 0;   // the script's
    uint64_t found = 0;  // the search's until its thread has ended
    HMODULE held = nullptr;
    HANDLE thread = nullptr;
    std::atomic<bool> stop{false};
    ULONGLONG next = 0, nextAsk = 0, waiting = 0;
    int tries = 0;
    bool applied = false;
    bool asked = false;
    bool failed = false;  // the last write: tried again at NEXT
    bool owed = false;    // silenced, and then the table was lost: looked for again even if only to put it back
};

}  // namespace mute