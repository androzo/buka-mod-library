"""The two ways the games turn names into numbers."""
import struct

def joaat(s):
    h = 0
    for c in s.lower().encode():
        h = (h + c) & 0xffffffff; h = (h + (h << 10)) & 0xffffffff; h ^= h >> 6
    h = (h + (h << 3)) & 0xffffffff; h ^= h >> 11
    return (h + (h << 15)) & 0xffffffff


def name64(s):
    """The game's 64-bit entry names: low half of MurmurHash3 x64 128, seed 0, of the lowercase name."""
    d = s.lower().encode(); M = (1 << 64) - 1; c1, c2 = 0x87c37b91114253d5, 0x4cf5ad432745937f; h1 = h2 = 0; rot = lambda x, r: (x << r | x >> 64 - r) & M; n = len(d)
    for i in range(0, n - 15, 16):
        k1, k2 = struct.unpack_from('<2Q', d, i); h1 ^= rot(k1 * c1 & M, 31) * c2 & M; h1 = (rot(h1, 27) + h2 & M) * 5 + 0x52dce729 & M; h2 ^= rot(k2 * c2 & M, 33) * c1 & M; h2 = (rot(h2, 31) + h1 & M) * 5 + 0x38495ab5 & M
    t = d[n // 16 * 16:].ljust(16, b'\0'); k1, k2 = struct.unpack('<2Q', t); h2 ^= rot(k2 * c2 & M, 33) * c1 & M; h1 ^= rot(k1 * c1 & M, 31) * c2 & M; h1 ^= n; h2 ^= n; h1 = h1 + h2 & M; h2 = h2 + h1 & M
    def f(k): k ^= k >> 33; k = k * 0xff51afd7ed558ccd & M; k ^= k >> 33; k = k * 0xc4ceb9fe1a85ec53 & M; return k ^ k >> 33
    h1, h2 = f(h1), f(h2); return h1 + h2 & M
