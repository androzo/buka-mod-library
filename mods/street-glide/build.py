"""Builds the Street Glide as a new GTA VI bike, without changing any of the game's.

  python mods/street-glide/prepare.py
  blender --background --factory-startup --python mods/street-glide/reduce.py -- local/bikes/stglide/pieces.npz local/bikes/stglide/levels.npz 75000 22000 9000
  python mods/street-glide/smooth.py
  python mods/street-glide/build.py

Writes local/bikes/stglide/stglide.bikepack. Nothing is written to the game folder or to the mods folder.
The template is a bike pack that already works in the game: its skeleton, physics, materials and records stay; its mesh goes away.
"""
import json
import re
import struct
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'tools'))
import gta  # noqa: E402
import gtav  # noqa: E402
import numpy as np  # noqa: E402
import zft  # noqa: E402
from prepare import TEXTURE  # noqa: E402

VERSION, PART, VEHICLE, SOUND = 0x51019114, 0x0caef606, 0xe59aa857, 176
# finish -> (color from 0 to 255, roughness, metal); color None = the bike's own texture
# and the template material (in the _hi). The blacks follow the VCPD one, which looks good in the game: 39 of 255, roughness 0.30
FINISHES = {
    'paint': ((38, 38, 40), .22, 0, 23),       # the game tints do not work on a new bike: the fairing came out white
    'aluminum': ((176, 177, 180), .30, 1, 24), 'black': ((40, 40, 41), .32, 0, 39), 'engine': ((62, 62, 64), .46, 0, 17),
    'plastic': ((56, 56, 57), .60, 0, 18), 'rubber': ((46, 46, 47), .85, 0, 32), 'white': ((232, 232, 230), .40, 0, 43),
    'mirror': ((225, 227, 230), .04, 1, 52), 'amber': ((230, 125, 12), .20, 0, 47), 'red': ((150, 8, 8), .20, 0, 49),
    'leather': (None, .60, 0, 42), 'disc': (None, .40, 1, 45), 'dash': (None, .30, 0, 31), 'gauges': (None, .30, 0, 40),
    'speakers': (None, .60, 0, 33), 'headlight': (None, .22, 0, 36), 'screen': (None, .30, 0, 34)}
LARGE = {'gauges': (1024, 1024), 'dash': (512, 512)}
LARGEST = 40000       # triangles per geometry, so that the indices fit in 16 bits


def images(bike):
    folder = gta.LOCAL / 'sources' / 'street-glide'
    m = gtav.Bike(next(folder.glob('*_hi.yft')))
    t = gtav.textures(next(folder.glob('*.ytd')))
    out_dir = {a: t[m.material_list()[i][0]]() for a, i in TEXTURE.items()}
    out_dir['leather'][:, :, :3] = (out_dir['leather'][:, :, :3] * 1.7).clip(0, 255)       # the GTA V leather disappears in the dark of VI
    return out_dir


def chunks(p, n, uv, t, bone):
    """The mesh in chunks that fit in one geometry."""
    for k in range(0, len(t), LARGEST):
        u, i = np.unique(t[k:k + LARGEST], return_inverse=True)
        yield p[u], n[u], uv[u], bone[u], i.reshape(-1, 3)


def gather(d, level, finish, m):
    """The pieces of a finish at one level, with the bone of each vertex."""
    P, N, U, T, O, k = [], [], [], [], [], 0
    for name in sorted({x.rsplit('|', 1)[0] for x in d.files if x.startswith('%d|%s|' % (level, finish))}):
        p, n, uv, t = (d[name + '|' + c] for c in ('p', 'n', 'uv', 't'))
        P.append(p), N.append(n), U.append(uv), T.append(t + k), O.append(np.full(len(p), m.id[name.split('|')[2]]))
        k += len(p)
    return tuple(np.concatenate(x) for x in (P, N, U, T, O)) if P else None


def model(payload, levels, numbers, image, places, codes):
    """A template .zft with the Street Glide mesh. numbers: which reduced levels go into each level of the file."""
    f = zft.Template(payload)
    m = f.m
    small = len(numbers) == 1 and numbers[0] == 3
    # The same finish uses, in every file, the material with the same texture code. In the template, each code has a single image;
    # suspicion (not proven in the game): with two images under one code, the game may show the far one up close too.
    # From far away the dash screen has no material of its own and goes with the black parts.
    here = {f.code(i, 3): i for i in f.free()}
    chosen = {a: here[codes[x[3]]] for a, x in FINISHES.items() if codes[x[3]] in here}
    if set(FINISHES) - set(chosen) - ({'screen'} if small else set()):
        raise SystemExit('the template does not have enough materials')
    for a, i in chosen.items():
        color, rough, metal, _ = FINISHES[a]
        w, h = (128, 128) if small else LARGE.get(a, (512, 512))
        f.texture(i, 0, zft.reduce(image[a], w, h) if color is None else color)
        f.texture(i, 3, (255, 255 * rough, 255 * metal))
    decal = f.free(buckets=3, slots=(0,))
    decal = next((i for i in decal if m.raw[f.sheets[i, 0] + 63] == zft.BC3), None)
    if decal is not None:
        f.texture(decal, 0, zft.reduce(image['decal'], 512, 512))
    tally = []
    for l, level in enumerate(numbers):
        sections = f.levels[l]
        queue = [s for s in sections if s.family == 0x5a693bbe and s.bucket == 0]
        summed = 0

        def by_slot(s, material, q, channels=None, no_uv=False):
            f.mesh(s, material, q[0], q[1], None if no_uv else q[2], q[3], q[4], channels)
            return len(q[4])

        for a, i in chosen.items():
            for b in [a] + [b for b in FINISHES if a == 'black' and b not in chosen]:
                if q := gather(levels, level, b, m):
                    for z in chunks(*q):
                        summed += by_slot(queue.pop(0), i, z)
        s = next((s for s in sections if s.family == 0x5a693bbe and s.bucket == 3), None)
        if (q := gather(levels, level, 'decal', m)) and s and decal is not None:
            summed += by_slot(s, decal, (q[0], q[1], q[2], q[4], q[3]))
        s = next((s for s in sections if s.family == 0xfa9cc069), None)
        if s:
            q = gather(levels, level, 'glass', m)
            summed += by_slot(s, s.mat, (q[0], q[1], q[2], q[4], q[3]), no_uv=True)
        # light glass: each bone carries the numbers the template uses on it, because that is what tells the game which light turns on
        p, n, uv, t, o = gather(levels, level, 'lens', m)
        remaining = set(np.unique(o).tolist())
        for s in (s for s in sections if s.family == 0x389206d1):
            has = remaining & set(np.unique(m.bones_of(s)).tolist())
            if not has:
                continue
            remaining -= has
            u, k = np.unique(t[np.isin(o[t[:, 0]], list(has))], return_inverse=True)
            channels = {c: np.zeros((len(u), s.w[c]), 'u1') for c in range(52) if s.w[c]}
            for b in has:
                for c, v in f.common(s, m.bone[b]).items():
                    channels[c][o[u] == b] = v
            summed += by_slot(s, s.mat, (p[u], n[u], None, o[u], k.reshape(-1, 3)), channels, no_uv=True)
        for s in sections:        # the template's far wheels are the game's own
            if id(s) not in f.done and {m.bone[b] for b in np.unique(m.bones_of(s))} == {'wheel_lf', 'wheel_lr'}:
                f.copy_over(s)
        tally.append((summed, sorted(m.bone[b] for b in remaining)))
    # skeleton: seat, lights and grips in the places of the Street Glide ones
    moved = {}
    bones = places['bones']
    for name in ('seat_f', 'seat_r', 'taillight_l', 'indicator_lr', 'indicator_rr', 'headlight_l', 'indicator_lf', 'indicator_rf'):
        moved[name] = f.move_bone(name, bones[name])
    f.move_bone('plate_r', bones['taillight_m'])
    from gta6 import GRIPS
    i = m.id['handlebars']
    R, where_ = np.linalg.inv(m.inv(i)[:3, :3]), m.world(i)
    found = 0
    for side in 'lr':
        out_dir, inside = GRIPS['hbgrip_' + side]
        form = {q: o for o, _, q in m.shapes() if q in (out_dir, inside)}
        # the shape farthest from the middle is the grip itself; the other keeps its distance from it
        place = {q: np.array(struct.unpack_from('<3f', m.raw, o + 16)) @ R + where_ for q, o in form.items()}
        grip = max(place, key=lambda q: abs(place[q][0]))
        d = np.array(places['grips'][side]) - place[grip]
        for q, o in form.items():
            struct.pack_into('<3f', f.v, o + 16, *((place[q] + d - where_) @ np.linalg.inv(R)))
            found += 1
    if found != 4:
        raise SystemExit('the four grip shapes were not found')
    return f.close_mesh(), f.bounds, moved, tally


def rename_bike(d, old_name, new_name):
    """The bike's name inside the model."""
    v = struct.unpack_from('<I', d, 8)[0] & ~15
    payload = d[16:16 + v]
    for end in (b'\0', b'.#ft\0'):
        a, b = old_name.encode() + end, new_name.encode() + end
        payload, n = re.subn(rb'(?<![a-z0-9_])' + re.escape(a), b.ljust(len(a), b'\0'), payload)
        if not n:
            raise SystemExit('name %s not found inside the model' % old_name)
    return d[:16] + payload + d[16 + v:]


INDEX, GROUP = 0x101, 528      # the name index of handlinginfo: groups of 16 control bytes and 16 rows of 32


def find_in_index(p, name):
    """(block, group, row) of the name in the index, in the place where the game looks for it, or None."""
    for b, (type_id, d, _) in enumerate(p.blocks):
        if type_id == INDEX:
            g = (name >> 7) & (len(d) // GROUP - 1)
            for i in range(16):
                if d[g * GROUP + i] == name & 127 and struct.unpack_from('<I', d, g * GROUP + 16 + 32 * i)[0] == name:
                    return b, g, i


def rename_in_index(p, old_name, new_name):
    """Replaces a name in the index. The name's code says which group the row belongs to; outside it the game cannot find the bike."""
    b, g, i = find_in_index(p, old_name) or sys.exit('the handlinginfo index does not have the template bike')
    d = p.blocks[b][1]
    if len(d) % GROUP or (n := len(d) // GROUP) & (n - 1):
        raise SystemExit('the handlinginfo index has another format')
    row = bytearray(d[g * GROUP + 16 + 32 * i:g * GROUP + 48 + 32 * i])
    struct.pack_into('<I', row, 0, new_name)
    d[g * GROUP + i] = 0x80     # free row
    d[g * GROUP + 16 + 32 * i:g * GROUP + 48 + 32 * i] = bytes(32)
    g = (new_name >> 7) & (n - 1)
    i = next((i for i in range(16) if d[g * GROUP + i] == 0x80), None)
    if i is None:
        raise SystemExit('the handlinginfo index is full')
    d[g * GROUP + i] = new_name & 127
    d[g * GROUP + 16 + 32 * i:g * GROUP + 48 + 32 * i] = row


def sheets(z, bike, c):
    """The template's records with their own names, without the siren, and every stock version equal to the chosen one (black)."""
    import game
    from hashes import joaat, name64
    from pso import Pso
    j = json.loads(z.read('pack.json'))
    old_name, new_name, base = j['name'], bike['name'], j['base']
    reg = {k: Pso(z.read('bike/%s.zmt' % k)) for k in game.RECS}
    info = reg['vehicleinfo']
    installed_game = game.Game(c['game'], c['vicerpf'], gta.LOCAL / 'cache')
    original = Pso(installed_game.records(base)['vehicleinfo'])
    ordering = [original.name(*x) for x in original.objects() if original.blocks[x[0]][0] == VERSION]
    versions = [x for x in info.objects() if info.blocks[x[0]][0] == VERSION]

    def list_of(b, o):
        n, tb, to = info.target(info.blocks[b][1], o + 32, 0x5c)
        return [info.get(tb, to + 4 * i, 4) for i in range(n)], info.blocks[tb][0]
    slot = {}
    for r in (info, Pso(installed_game.table('common')), Pso(installed_game.table('merged'))):
        for b, o in r.objects():
            if r.blocks[b][0] == PART:
                slot.setdefault(r.name(b, o), r.get(b, o + [h for h, _ in r.hashes(PART)][1], 4))
    item_list, type_id = list_of(*versions[ordering.index(int(bike['factory_version'], 16))])
    out_dir = {int(x, 16) for x in bike['no_siren']}
    before = len(item_list)
    item_list = [x for x in item_list if slot.get(x) not in out_dir]
    if before - len(item_list) != len(out_dir):
        raise SystemExit('the template siren is not as expected')
    names = {p.name(b, o) for p in reg.values() for b, o in p.objects()} - {0}
    n64 = name64(old_name), name64(new_name)
    swap = {x: joaat('%s_%08x' % (new_name, x)) for x in names}
    swap[joaat(old_name)] = joaat(new_name)
    swap[n64[0] & 0xffffffff] = n64[1] & 0xffffffff
    if len(set(swap.values())) != len(swap) or set(swap.values()) & set(slot):
        raise SystemExit('two records ended up with the same name')
    for b, o in versions:
        q = info.alloc(type_id, struct.pack('<%dI' % len(item_list), *item_list), 16)
        struct.pack_into('<2IQ', info.blocks[b][1], o + 32, len(item_list), len(item_list), (q[0] + 1) | q[1] << 20)
    for p in reg.values():
        for b, o, w in {q for x in p.objects() for q in p.walk(p.blocks[x[0]][0], *x)}:
            v = p.get(b, o, w)
            if w == 8 and v == n64[0]:
                p.put(b, o, 8, n64[1])
            elif w == 4 and v in swap:
                p.put(b, o, 4, swap[v])
    rename_in_index(reg['handlinginfo'], joaat(old_name), joaat(new_name))
    # the full name in the vehicle record: the game uses it to look up the text of the bike's name
    text = [d for t, d, _ in info.blocks if t == 0x10 and d.count(old_name.encode() + b'\0') == 1]
    if len(text) != 1 or len(new_name) > len(old_name):
        raise SystemExit('the template name was not found in the vehicle record')
    i = text[0].index(old_name.encode() + b'\0')
    text[0][i:i + len(old_name)] = new_name.encode().ljust(len(old_name), b'\0')
    b, o = next(x for x in info.objects() if info.blocks[x[0]][0] == VEHICLE)
    info.put(b, o + SOUND, 4, joaat(base))
    return reg, j, len(item_list)


def main():
    sys.stdout.reconfigure(encoding='utf8')
    c, bike = gta.config(), json.loads((HERE / 'bike.json').read_text('utf8'))
    sys.path.insert(0, c['installer'])
    from lists import loose
    out_dir = gta.LOCAL / 'bikes' / bike['name']
    levels, places = np.load(out_dir / 'smooth.npz'), json.loads((out_dir / 'places.json').read_text())
    image = images(bike)
    z = zipfile.ZipFile(c['vcpd_template'])
    reg, j, n = sheets(z, bike, c)
    body, number = {}, 0
    f = zft.Template(z.read('bike/%s_hi.zft' % j['name']))
    codes = {i: f.code(i, 3) for i in f.free()}
    for x, goals in bike['levels'].items():
        d, bounds, moved, tally = model(z.read('bike/%s%s.zft' % (j['name'], x)), levels, list(range(number, number + len(goals))), image, places, codes)
        number += len(goals)
        body[x] = rename_bike(d, j['name'] + x, bike['name'] + x)
        print('%-5s %5.1f MB, triangles and lights without glass per level: %s' % (x or 'far', len(d) / 1e6, tally))
        if x == '_hi':
            bounds_hi, lamp_list = bounds, moved
    lamps = {k: [v[0], lamp_list[k][1] if k in lamp_list else v[1]] for k, v in j['lamps'].items()}
    pack = dict(format=1, name=bike['name'], base=j['base'], title=bike['title'], credit={}, handling=j.get('handling') or {}, lamps=lamps, box=bounds_hi)
    readme = '%s: new bike for GTA VI. Spawn name: %s\nMesh converted from a GTA V mod made by someone else: for personal use only.\n' % (bike['title'], bike['name'])
    out_file = out_dir / (bike['name'] + '.bikepack')
    with zipfile.ZipFile(out_file, 'w', zipfile.ZIP_DEFLATED) as s:
        s.writestr('pack.json', json.dumps(pack, indent=1))
        s.writestr('README.txt', readme)
        for x, d in body.items():
            s.writestr('bike/%s%s.zft' % (bike['name'], x), d)
        for k, p in reg.items():
            s.writestr('bike/%s.zmt' % k, loose(p.build()))
    print('%d standard parts; %s (%.1f MB)' % (n, out_file, out_file.stat().st_size / 1e6))


if __name__ == '__main__':
    main()