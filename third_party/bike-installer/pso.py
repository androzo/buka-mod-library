"""Reads and extends the game's vehicle records (memory images marked 0DRP). Field kinds as in the GPL Car Maker's register reader."""
import struct
U = struct.unpack_from
BASE = 0x50000000
SCAL = {1: 1, 0x10: 1, 0x11: 1, 0x12: 2, 0x13: 2, 0x20: 2, 0x60: 2, 0x14: 4, 0x15: 4, 0x21: 4, 0x4a: 4, 0x4d: 4, 0x62: 4, 0x16: 8, 0x17: 8, 0x4f: 8, 0x33: 16, 0x34: 16, 0x35: 16, 0x44: 16}
NAME, CAR = 0xe6e17f14, 0xe59aa857


class Pso:
    def __init__(self, d):
        self.src = d = bytes(d[16:] if d[:4] == b'RSC8' else d); off = lambda o: U('<Q', d, o)[0] - BASE
        self.tab = [off(0x28 + 8 * k) if U('<Q', d, 0x28 + 8 * k)[0] else None for k in range(4)]; self.cnt = U('<4H', d, 0x48); self.rootno = U('<I', d, 0x20)[0]
        self.blocks = []; self.st = {}
        for k in range(self.cnt[2]):
            t, n = U('<2I', d, self.tab[2] + 16 * k); a = off(self.tab[2] + 16 * k + 8); self.blocks.append([t, bytearray(d[a:a + n]), a])
        for k in range(self.cnt[0]):
            a = self.tab[0] + 32 * k; p = off(a + 16); n = U('<I', d, a + 28)[0] >> 16
            self.st[U('<I', d, a)[0]] = (U('<I', d, a + 24)[0], [U('<IIBBHI', d, p + 16 * i) for i in range(n)])
        self.grown = set()
    @property
    def root(self): return self.rootno - 1
    @staticmethod
    def loc(v): return (v & 0xfffff) - 1, v >> 20
    def objects(self):
        b = self.blocks[self.root][1]; n = U('<I', b, 0x28)[0]; li, lo = self.loc(U('<Q', b, 0x30)[0]); return [self.loc(U('<Q', self.blocks[li][1], lo + 8 * i)[0]) for i in range(n)]
    def ptrs(self, t, base=0):
        """(offset, kind, element description list) of each pointing field, those of inner structures too."""
        pend = []
        for f in self.st[t][1]:
            h, at, k, _, _, ex = f
            if h == 0x100: pend.append(f); continue
            if k == 5: yield from self.ptrs(ex, base + at)
            elif k in (0x5c, 0x50, 0x52): yield base + at, k, pend
            elif k in (0x42, 7): yield base + at, k, [f]
            pend = []
    def target(self, b, o, k):
        n = U('<I', b, o)[0] if k == 0x5c else U('<H', b, o + 8)[0] if k in (0x50, 0x52) else 1; v = U('<Q', b, o + (8 if k == 0x5c else 0))[0]
        return (n, *self.loc(v)) if n and v else (0, 0, 0)
    def hashes(self, t, base=0):
        for h, at, k, _, _, ex in self.st[t][1]:
            if h == 0x100: continue
            if k == 5: yield from self.hashes(ex, base + at)
            elif k == 0x4a: yield base + at, 4
            elif k == 0x4f: yield base + at, 8
    def walk(self, t, bi, o, n=1, seen=None):
        """Every hash place of n structures and of all they point at: (block, offset, 4 or 8)."""
        seen = set() if seen is None else seen
        for i in range(n):
            a = o + i * self.st[t][0]
            if (bi, a, t) in seen: continue
            seen.add((bi, a, t))
            for h, w in self.hashes(t): yield bi, a + h, w
            for p, k, e in self.ptrs(t):
                c, tb, to = self.target(self.blocks[bi][1], a + p, k)
                if c and k == 7: yield from self.walk(self.blocks[tb][0], tb, to, 1, seen)
                elif c and k != 0x42: yield from self._list(tb, to, c, e, len(e) - 1, seen)
    def _list(self, bi, o, n, e, lv, seen):
        k, ex = e[lv][2], e[lv][5]
        if k == 5: yield from self.walk(ex, bi, o, n, seen)
        elif k == 0x5c:
            for i in range(n):
                c, tb, to = self.target(self.blocks[bi][1], o + 16 * i, k)
                if c: yield from self._list(tb, to, c, e, lv - 1, seen)
        elif k in (0x4a, 0x4f):
            w = SCAL[k]
            for i in range(n): yield bi, o + w * i, w
    def name(self, bi, o):
        t = self.blocks[bi][0]; f = next((f for f in self.st[t][1] if f[0] == NAME), None); return U('<I', self.blocks[bi][1], o + f[1])[0] if f else 0
    def get(self, b, o, w): return U('<I' if w == 4 else '<Q', self.blocks[b][1], o)[0]
    def put(self, b, o, w, v): struct.pack_into('<I' if w == 4 else '<Q', self.blocks[b][1], o, v)
    def text(self, b, o): d = self.blocks[b][1]; return bytes(d[o:d.index(0, o)])
    # ---- growing
    def alloc(self, t, data, align):
        """Room for data in a block of its kind: the last one that still has room (1 MB at most), else a new block."""
        for i in range(len(self.blocks) - 1, -1, -1):
            b = self.blocks[i]
            if b[0] == t and i != self.root and len(b[1]) + len(data) + align <= 0x100000: break
        else: self.blocks.append([t, bytearray(), None]); i = len(self.blocks) - 1; b = self.blocks[i]
        b[1] += bytes(-len(b[1]) % align); o = len(b[1]); b[1] += data; self.grown.add(i); return i, o
    def take(self, src, bi, o):
        """Copies one object of another record in here, with everything it points at. Gives its pointer."""
        done = {}
        def struct_(t, b, a, n):
            key = (t, b, a, n)
            if key in done: return done[key]
            z = src.st[t][0]
            if self.st.get(t, (0,))[0] != z or [f[:3] for f in self.st[t][1]] != [f[:3] for f in src.st[t][1]]: raise ValueError('structure %08x differs between the two records' % t)
            r = done[key] = self.alloc(t, src.blocks[b][1][a:a + n * z], z)
            for i in range(n):
                for p, k, e in src.ptrs(t):
                    c, tb, to = src.target(src.blocks[b][1], a + i * z + p, k); here = r[1] + i * z + p + (8 if k == 0x5c else 0)
                    if not c: q = None
                    elif k == 7: q = struct_(src.blocks[tb][0], tb, to, 1)
                    elif k == 0x42: q = raw(src.blocks[tb][0], tb, to, len(src.text(tb, to)) + 1, 1)
                    else: q = lst(tb, to, c, e, len(e) - 1)
                    self.put(r[0], here, 8, 0 if q is None else (q[0] + 1) | q[1] << 20)
            return r
        def raw(t, b, a, n, al):
            key = (t, b, a, -n)
            if key not in done: done[key] = self.alloc(t, src.blocks[b][1][a:a + n], al)
            return done[key]
        def lst(b, a, n, e, lv):
            k, ex = e[lv][2], e[lv][5]
            if k == 5: return struct_(ex, b, a, n)
            if k == 0x5c:
                r = self.alloc(src.blocks[b][0], src.blocks[b][1][a:a + 16 * n], 16)
                for i in range(n):
                    c, tb, to = src.target(src.blocks[b][1], a + 16 * i, k); q = lst(tb, to, c, e, lv - 1) if c else None; self.put(r[0], r[1] + 16 * i + 8, 8, 0 if q is None else (q[0] + 1) | q[1] << 20)
                return r
            return raw(src.blocks[b][0], b, a, n * SCAL[k], max(SCAL[k], 1))
        return struct_(src.blocks[bi][0], bi, o, 1)
    def append(self, b, at, new):
        """More hashes at the end of a list (kind 0x5c) that sits at this place. The list moves to a spot with room."""
        n, tb, to = self.target(self.blocks[b][1], at, 0x5c)
        if not n: raise ValueError('the list to add to is empty')
        q = self.alloc(self.blocks[tb][0], bytes(self.blocks[tb][1][to:to + 4 * n]) + struct.pack('<%dI' % len(new), *new), 16); struct.pack_into('<2IQ', self.blocks[b][1], at, n + len(new), n + len(new), (q[0] + 1) | q[1] << 20)
    def learn(self, src, types):
        """Kinds of structure this record has no description of yet, taken over from another record."""
        want = list(types)
        for t in want: want += [f[5] for f in src.st[t][1] if f[5] in src.st and f[5] not in want]      # with what is inside them
        new = [t for t in dict.fromkeys(want) if t not in self.st]
        if not new: return
        row = {U('<I', src.src, src.tab[0] + 32 * k)[0]: src.tab[0] + 32 * k for k in range(src.cnt[0])}; d = bytearray(self.src); d += bytes(-len(d) % 16); add = []
        for t in new: a = row[t]; p = U('<Q', src.src, a + 16)[0] - BASE; n = U('<I', src.src, a + 28)[0] >> 16; r = bytearray(src.src[a:a + 32]); struct.pack_into('<Q', r, 16, BASE + len(d)); d += src.src[p:p + 16 * n]; add.append(bytes(r)); self.st[t] = src.st[t]
        t0 = len(d); d += d[self.tab[0]:self.tab[0] + 32 * self.cnt[0]] + b''.join(add); struct.pack_into('<Q', d, 0x28, BASE + t0); struct.pack_into('<H', d, 0x48, self.cnt[0] + len(add)); self.src = bytes(d); self.tab[0] = t0; self.cnt = (self.cnt[0] + len(add), *self.cnt[1:])
    def add_objects(self, refs):
        b = self.blocks[self.root][1]; n, cap = U('<2I', b, 0x28); li, lo = self.loc(U('<Q', b, 0x30)[0]); old = bytes(self.blocks[li][1][lo:lo + 8 * n]); new = old + b''.join(struct.pack('<Q', (i + 1) | o << 20) for i, o in refs)
        if lo == 0 and len(self.blocks[li][1]) in (8 * n, 8 * cap): self.blocks[li][1] = bytearray(new); self.grown.add(li)
        else: li, lo = self.alloc(self.blocks[li][0], new, 8); struct.pack_into('<Q', self.blocks[self.root][1], 0x30, (li + 1) | lo << 20)
        struct.pack_into('<2I', self.blocks[self.root][1], 0x28, n + len(refs), n + len(refs))
    def build(self):
        """The old image as it was (with changed values), grown blocks after it, then the new block table."""
        d = bytearray(self.src); at = []
        for i, (t, b, a) in enumerate(self.blocks):
            if a is not None and i not in self.grown: d[a:a + len(b)] = b; at.append(a)
            else: d += bytes(-len(d) % 16); at.append(len(d)); d += b
        if self.grown:
            d += bytes(-len(d) % 16); t0 = len(d)
            for (t, b, _), a in zip(self.blocks, at): d += struct.pack('<IIQ', t, len(b), BASE + a)
            struct.pack_into('<Q', d, 0x38, BASE + t0); struct.pack_into('<H', d, 0x4c, len(self.blocks))
        return bytes(d)
