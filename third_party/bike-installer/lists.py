"""The game's shared lists of vehicles, with new ones added."""
import struct, numpy as np
from hashes import joaat, name64
from pso import Pso
from psin import Psin

U = struct.unpack_from


GENERAL, ENGINE, CURVE, BRAKES, RIDE = 0xb4e0f8b0, 0x6fdd2f18, 0x88d3a1a3, 0xedf48412, 0x53c1e998


FIELDS = {'mass': (GENERAL, 0x23762435, None), 'drag': (GENERAL, 0x864aaadd, None), 'mass_center': (GENERAL, 0x9044a6a6, None), 'inertia': (GENERAL, 0x95d1533a, None),
          'top_speed': (ENGINE, 0xb52d7a76, None), 'gears': (ENGINE, 0x15add5ef, None), 'drive': (ENGINE, 0xcd3a36a5, None), 'shift_up': (ENGINE, 0xcdb4d0b9, None), 'shift_down': (ENGINE, 0x0d90486e, None),
          'lean': (RIDE, 0x246e6771, None), 'lean_max': (RIDE, 0x20afc101, None), 'brake_balance': (BRAKES, 0x26689441, None), 'grip': (BRAKES, 0x4317f291, None), 'brakes': (BRAKES, 0xe490391b, None)}


KEY = {k: '%08x/%08x' % v[:2] for k, v in FIELDS.items()}


def loose(image):
    """A record as a file of its own. The game gives it memory in whole pages of 64 KB, and the image's page table (its pointer is at 8) says in how many
    pieces: one when it is under 64 KB or a whole number of pages, else two. Bigger ones are filled up to whole pages here, or the game crashes on their last part."""
    d = bytearray(image)
    if len(d) >= 0x10000: d += bytes(-len(d) % 0x10000)
    struct.pack_into('<B', d, U('<Q', d, 8)[0] - 0x50000000 + 8, 1); return struct.pack('<4s3I', b'RSC8', 0x1f03, len(d), 3) + bytes(d)


def merge(merged, bikes):
    """The game's one record of all vehicles with the bikes' own inside. bikes: list of (vehicleinfo, lights)."""
    m = Pso(merged); have = {m.name(b, o) for b, o in m.objects()}
    for recs in bikes:
        for r in recs:
            p = Pso(r); obs = p.objects(); hit = [h for h in (p.name(b, o) for b, o in obs) if h and h in have]
            if hit: raise ValueError('two vehicles use the same inner name (%08x)' % hit[0])
            have |= {p.name(b, o) for b, o in obs}; m.add_objects([m.take(p, b, o) for b, o in obs])
    return m.build()


def vehicle_list(raw, donor, names):
    p = Psin(raw); n = 0
    for bi, (k, b) in enumerate(list(p.blocks)):
        if k not in p.st: continue
        z = p.st[k][0]
        for o in range(0, len(b) - z + 1, z):
            for off, t in p.refs_in(k):
                if t != 92: continue
                c = (bi, o + off)
                for x in p.items(c, t):
                    kind = p.blocks[x[0]][0]; r = p.rec(x) if kind in (0x44, 0x4a) else b''
                    if kind == 0x44 and r[15] == 0x80 | len(donor) - 1 and r[:len(donor)].lower() == donor.encode() or kind == 0x44 and r[15] == 0x80 | len(donor) and r[:len(donor)].lower() == donor.encode():
                        d = r[15] - len(donor)
                        for m in names: e = m.encode(); p.append(c, t, text16(p, x[0], e, d) if len(e) > 14 else e.ljust(15, b'\0') + bytes([d + len(e)]))
                        n += 1; break
                    if kind == 0x4a and U('<I', r)[0] == joaat(donor):
                        for m in names: p.append(c, t, struct.pack('<I', joaat(m)))
                        n += 1; break
    if n < 2: raise ValueError('the list of vehicles is not as expected')
    return p.build()


def asset_map(raw, donor, bikes):
    """bikes: name -> (function that moves a lamp point, box of the model)."""
    p = Psin(raw); root = p.at(p.root); c, m = p.field(p.blocks[root[0]][0], root, 0xb411fa7e); D = name64(donor)
    rows = [(p.at(p.u64(x)), p.u64(x)) for x in p.items(c, m[2])]; rows = [(a, r) for a, r in rows if p.blocks[a[0]][0] in (0x6b510a2, 0x35113883) and p.u64(a, 8) == D]
    if sorted(p.blocks[a[0]][0] for a, _ in rows) != [0x6b510a2, 0x35113883]: raise ValueError("the base bike's rows are not as expected")
    for name, (shift, box) in bikes.items():
        for a, ref in rows:
            r = bytearray(p.rec(a)); struct.pack_into('<Q', r, 8, name64(name))
            if p.blocks[a[0]][0] == 0x35113883:
                l = p.at(U('<Q', r, 24)[0]); lod = bytearray(p.rec(l)); q = p.items((l[0], l[1] + 8), 92); nm = [p.u64(x) for x in q]; new = [name64(name + s) for v in nm for s in ('_hi', '_mid', '') if name64(donor + s) == v]
                if len(new) != len(nm): raise ValueError("the base bike's model list is not as expected")
                struct.pack_into('<Q', lod, 16, p.ref(q[0][0], p.alloc(q[0][0], struct.pack('<%dQ' % len(new), *new)), U('<Q', lod, 16)[0])); struct.pack_into('<Q', r, 24, p.ref(l[0], p.alloc(l[0], lod), U('<Q', r, 24)[0]))
                v = p.items((a[0], a[1] + 112), 92)
                if v: d = np.array([U('<4f', p.rec(x)) for x in v]); d[:, :3] = shift(d[:, :3]); struct.pack_into('<Q', r, 120, p.ref(v[0][0], p.alloc(v[0][0], d.astype('<f4').tobytes()), U('<Q', r, 120)[0]))
                if box is not None: struct.pack_into("<4f", r, 80, *box[:3], 0); struct.pack_into("<4f", r, 96, *box[3:], 0)
            p.append(c, m[2], struct.pack('<Q', p.ref(a[0], p.alloc(a[0], r), ref)))
    return p.build()


class Handling:
    def __init__(s, raw):
        s.p = Psin(raw); s.root = s.p.at(s.p.root); s.c, s.m = s.p.field(0xc182020b, s.root, 0xd7d2768d); s.rows = {}
        for x in s.p.items(s.c, s.m[2]): r = s.p.u64(x); a = s.p.at(r); s.rows.setdefault(s.p.u32(a, 8), (a, r))
    def parts(s, h):
        a = s.rows[h][0]; return {s.p.blocks[y[0]][0]: y for y in (s.p.at(s.p.u64(x)) for x in s.p.items((a[0], a[1] + 16), 92))}
    def fields(s, kind, at, path='', d=0):
        """Every number of a part, the lists' ones too: (path, place, how many)."""
        for name, off, k, sub, rf, ex in s.p.st[kind][1]:
            if name == 0x100: continue
            q, w = (at[0], at[1] + off), '%s%08x' % (path, name)
            if k in (0x21,): yield w, q, 1
            elif k == 0x33: yield w, q, 3
            elif k == 5: yield from s.fields(ex, q, w + '.', d + 1)
            elif k == 7:
                y = s.p.u64(q)
                if y & (1 << 56) - 1: y = s.p.at(y); yield from s.fields(s.p.blocks[y[0]][0], y, w + '.', d + 1) if s.p.blocks[y[0]][0] in s.p.st else ()
            elif k in (92, 82):
                it = s.p.items(q, k)
                if not it: continue
                kk = s.p.blocks[it[0][0]][0]
                if kk == 0x21: yield w, it[0], len(it)
                elif kk in s.p.st:
                    for i, x in enumerate(it): yield from s.fields(kk, x, '%s[%d].' % (w, i), d + 1)
    def values(s, donor):
        """Every number a bike's row holds, by 'part/field'."""
        out = {}
        for kind, at in s.parts(joaat(donor)).items():
            for w, q, n in s.fields(kind, at): out['%08x/%s' % (kind, w)] = list(U('<%df' % n, s.p.blocks[q[0]][1], q[1]))
        return out
    def add(s, donor, name, change):
        """A row of its own for the new bike. change: 'part/field' -> numbers."""
        p = s.p; a, ref = s.rows[joaat(donor)]; r = bytearray(p.rec(a)); struct.pack_into('<I', r, 8, joaat(name)); it = p.items((a[0], a[1] + 16), 92); new = []
        for x in it: v = p.u64(x); y = p.at(v); new.append(p.ref(y[0], p.alloc(y[0], p.clone(p.blocks[y[0]][0], p.rec(y))), v))
        struct.pack_into('<Q', r, 24, p.ref(it[0][0], p.alloc(it[0][0], struct.pack('<%dQ' % len(new), *new)), U('<Q', r, 24)[0])); o = p.alloc(a[0], r); nr = p.ref(a[0], o, ref); p.append(s.c, s.m[2], struct.pack('<Q', nr)); s.rows[joaat(name)] = ((a[0], o), nr)
        left = dict(change)
        for kind, at in s.parts(joaat(name)).items():
            for w, q, n in s.fields(kind, at):
                v = left.pop('%08x/%s' % (kind, w), None)
                if v is not None:
                    if '%08x/%s' % (kind, w) == KEY['gears'] and len(v) != n:      # another number of gears: a list of its own
                        mb = p.member(kind, 0x15add5ef); c = (at[0], at[1] + mb[1]); ro, no, form = p.cont(None, mb[2]); l = p.ref(q[0], p.alloc(q[0], struct.pack('<%df' % len(v), *v)), p.u64(c, ro)); p.put(c, ro, '<Q', l); struct.pack_into(form, p.blocks[c[0]][1], c[1] + no, len(v), len(v)); continue
                    if len(v) != n: raise ValueError('wrong number of values for ' + w)
                    struct.pack_into('<%df' % n, p.blocks[q[0]][1], q[1], *v)
        if left: raise ValueError('the handling row has no ' + ', '.join(left))
    def build(s): return s.p.build()


def text16(p, bi, e, like): raise ValueError('names of at most 14 letters work, please pick a shorter one')
