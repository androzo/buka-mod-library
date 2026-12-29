// Silences and restores the spare motorcycle sound of a made-up sound table in this program's own memory.
#include "../src/mute.h"

#include <cstdio>
#include <cstring>

static int g_bad, g_all;
static void check(bool ok, const char* what) {
    g_all++;
    g_bad += !ok;
    printf("%s %s\n", ok ? "pass" : "FAIL", what);
}

static mute::Event until(mute::Engine& e, bool silent, int ms) {
    for (const ULONGLONG end = GetTickCount64() + ms; GetTickCount64() < end; Sleep(1)) {
        const mute::Event got = e.update(silent);
        if (got != mute::NONE && got != mute::LOOKING) return got;
    }
    return mute::NONE;
}

int main() {
    const size_t SIZE = 0xBA0000, REGION = 1ull << 30;  // in the game the table is in a region this big
    char* region = static_cast<char*>(VirtualAlloc(nullptr, REGION, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
    if (!region) return 1;
    memset(region, 1, REGION);
    char* block = region + REGION - SIZE;  // at the end: the search goes through all of it
    char* data = block + 8;
    memcpy(data + mute::CARD, mute::CARD_IS, sizeof mute::CARD_IS);
    memcpy(data + mute::SET, mute::SET_IS, sizeof mute::SET_IS);
    memcpy(data + mute::EMPTY, mute::EMPTY_IS, sizeof mute::EMPTY_IS);
    uint32_t* pairs = reinterpret_cast<uint32_t*>(data + mute::PAIRS);
    const auto fill = [&](const uint32_t (&ids)[mute::PARTS]) {
        for (int i = 0; i < mute::PARTS; i++) { pairs[i * 2] = mute::NAMES[i]; pairs[i * 2 + 1] = ids[i]; }
    };
    const auto are = [&](const uint32_t (&ids)[mute::PARTS]) {
        for (int i = 0; i < mute::PARTS; i++) if (pairs[i * 2] != mute::NAMES[i] || pairs[i * 2 + 1] != ids[i]) return false;
        return true;
    };
    fill(mute::WAS);
    uint32_t* word = pairs + mute::ENGINE_PART * 2 + 1;
    std::vector<char> before(block, block + SIZE);
    before[8 + mute::CARD] = 0;  // the copy isn't a table
    const auto same = [&] {
        before[8 + mute::CARD] = 9;
        const bool yes = !memcmp(before.data(), block, SIZE);
        before[8 + mute::CARD] = 0;
        return yes;
    };

    LARGE_INTEGER from, to, second;
    QueryPerformanceFrequency(&second);
    QueryPerformanceCounter(&from);
    mute::State is = mute::MIXED;
    bool all = true;
    for (int i = 0; i < 50; i++) all = mute::isTable(reinterpret_cast<uint64_t>(data), &is) && all;
    QueryPerformanceCounter(&to);
    const double ms = static_cast<double>(to.QuadPart - from.QuadPart) * 1000 / static_cast<double>(second.QuadPart) / 50;
    printf("the check takes %.3f ms\n", ms);
    check(all && is == mute::ORIGINAL && ms < 1, "the check costs the game nothing");

    mute::Engine& e = *new mute::Engine;
    check(until(e, false, 200) == mute::NONE && same(), "nothing happens until asked");
    check(until(e, true, 5000) == mute::SILENCED && are(mute::WANT), "silenced");
    fill(mute::WAS);
    check(same(), "only those words changed");
    *word = mute::WANT[mute::ENGINE_PART];
    check(mute::isTable(reinterpret_cast<uint64_t>(data), &is) && is == mute::MIXED, "half changed is seen as such");
    check(until(e, true, 4000) == mute::SILENCED && are(mute::WANT), "silenced again when the game puts it back");
    check(until(e, false, 1000) == mute::RESTORED && same(), "restored");
    check(until(e, true, 1000) == mute::SILENCED, "silenced once more");
    e.restore();
    check(same(), "restored when the mod is unloaded");
    check(until(e, true, 300) == mute::NONE && same(), "and left alone after that");

    data[mute::EMPTY] = 7;  // another version of the game
    mute::Engine& other = *new mute::Engine;
    check(until(other, true, 5000) == mute::NOT_FOUND && are(mute::WAS), "not touched when the empty part isn't there");
    data[mute::EMPTY] = 0;
    mute::Engine& third = *new mute::Engine;
    check(until(third, true, 5000) == mute::SILENCED, "found by another");
    data[mute::CARD] = 7;
    check(until(third, false, 1000) == mute::CHANGED && are(mute::WANT), "not written when the table changed");
    data[mute::CARD] = 9;
    fill(mute::WAS);
    check(until(third, false, 25000) == mute::RESTORED && until(third, false, 200) == mute::NONE, "a table loaded again with its engine is left as it is");
    third.restore();

    // the quick way: the game's own list of tables, behind the code that reads it
    fill(mute::WAS);
    std::vector<uint8_t> image(mute::GETTER + 64), manager(0x70), list(3 * 0xF8);
    const uint64_t at = reinterpret_cast<uint64_t>(image.data()), managerAt = reinterpret_cast<uint64_t>(manager.data()),
                   listAt = reinterpret_cast<uint64_t>(list.data()), dataAt = reinterpret_cast<uint64_t>(data);
    const uint8_t code[] = {0x48, 0x63, 0xC1, 0x48, 0x8D, 0x15, 0x16, 0, 0, 0, 0x48, 0x8B, 0x04, 0xC2, 0xC3};  // reads 32 bytes on
    memcpy(&image[mute::GETTER], code, sizeof code);
    check(mute::ask(at) == 0, "asked before the game has its tables");
    memcpy(&image[mute::GETTER + 32], &managerAt, 8);
    memcpy(&manager[0x58], &listAt, 8);
    manager[0x60] = 3;
    check(mute::ask(at) == 0, "asked before this table is loaded");
    mute::Engine& quick = *new mute::Engine;
    quick.image = at;
    check(until(quick, true, 100) == mute::NONE, "waits for it");
    memcpy(&list[2 * 0xF8 + 0x10], &dataAt, 8);
    const ULONGLONG asked = GetTickCount64();
    const mute::Event first = until(quick, true, 1000);
    const int took = static_cast<int>(GetTickCount64() - asked);
    printf("event %d after %d ms\n", first, took);
    check(first == mute::SILENCED && took < 150 && are(mute::WANT), "silent at once when it loads");
    fill(mute::WAS);
    check(until(quick, true, 1000) == mute::SILENCED, "and again when the game puts it back");
    quick.restore();
    check(are(mute::WAS), "restored after the quick way");
    check(until(quick, true, 200) == mute::NONE && are(mute::WAS), "and left alone after the quick way too");

    // the table loads while the search is under way: the search must neither hold the answer back nor be what finds it
    memset(&list[2 * 0xF8 + 0x10], 0, 8);
    data[mute::CARD] = 7;
    mute::Engine& late = *new mute::Engine;
    late.image = at;
    late.patience = 0;
    check(late.update(true) == mute::LOOKING, "searches when asking goes on failing");
    data[mute::CARD] = 9;
    memcpy(&list[2 * 0xF8 + 0x10], &dataAt, 8);
    const ULONGLONG loaded = GetTickCount64();
    check(until(late, true, 1000) == mute::SILENCED && GetTickCount64() - loaded < 150, "silent at once even during the search");
    late.restore();
    check(are(mute::WAS), "restored during the search");

    image[mute::GETTER] = 0;
    check(mute::ask(at) == 0, "another build isn't asked");
    fill(mute::WAS);
    DWORD old;
    VirtualProtect(word, 4, PAGE_READONLY, &old);
    check(!mute::isTable(reinterpret_cast<uint64_t>(data), &is), "not taken when it can't be written");
    VirtualProtect(word, 4, PAGE_READWRITE, &old);
    data[mute::CARD] = 7;  // nothing to find: the search below has the whole region to go through
    mute::Engine& last = *new mute::Engine;
    last.update(true);
    Sleep(30);
    const bool busy = last.update(true) == mute::NONE;
    const ULONGLONG t = GetTickCount64();
    last.restore();
    check(busy && GetTickCount64() - t < 100, "a search under way ends at once");
    printf(g_bad ? "FAIL: %d of %d\n" : "PASS: %d of %d\n", g_bad ? g_bad : g_all, g_all);
    return g_bad;
}