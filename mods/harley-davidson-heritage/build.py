"""Builds a new bike from one of the game's, without changing the original.

  python mods/harley-davidson-heritage/build.py

Reads bike.json and writes to local/bikes/<name>/: the bike's pack (.bikepack) and the models that replace the game's.
Nothing is written to the game folder or to the mods folder.

The readers of the game's records come from the Bike Installer source code (GNU GPL v3), in third_party/bike-installer.
"""
import json
import re
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'tools'))
import gta  # noqa: E402
import new_mesh  # noqa: E402
import lods  # noqa: E402
import numpy as np  # noqa: E402
import grips  # noqa: E402
import zones  # noqa: E402
from mesh import Model  # noqa: E402

VEHICLE, VERSION, PART, FIXED_COLOR = 0xe59aa857, 0x51019114, 0x0caef606, 0xb94308f5
REGION, MATERIAL, TINT = 0xca2065a9, 0x7a84e7bf, 0x2c89a8d2
CHROME, NO_TINT = {0xf63e35b8, 0xed929786, 0x9ff7793e}, 0x42725904
SOUND = 176       # place of the sound name in the bike record: stays that of the base


class Records:
    """The game's part records, looked up by the code of their name."""

    def __init__(self, *records_in):
        self.where_ = {}
        for p in records_in:
            for b, o in p.objects():
                self.where_.setdefault(p.name(b, o), (p, b, o))
        self.part_ids = {n for n in self.where_ if self.type_id(n) == PART}

    def type_id(self, n):
        p, b, _ = self.where_[n]
        return p.blocks[b][0]

    def field_value(self, n, name):
        p, b, o = self.where_[n]
        return next((p.get(b, o + f[1], 4) for f in p.st[p.blocks[b][0]][1] if f[0] == name), 0)

    def slot(self, n):
        p, b, o = self.where_[n]
        return p.get(b, o + [h for h, _ in p.hashes(PART)][1], 4)

    def finish(self, n):
        """{region: (material, tint)} of a finish part."""
        p, b, o = self.where_[n]
        r = [p.get(*q) for q in p.walk(PART, b, o)][3:]
        return {self.field_value(x, REGION): (self.field_value(x, MATERIAL), self.field_value(x, TINT))
                for x in r if x in self.where_ and self.type_id(x) == FIXED_COLOR}


def list_of(p, b, o):
    n, tb, to = p.target(p.blocks[b][1], o + 32, 0x5c)
    return [p.get(tb, to + 4 * i, 4) for i in range(n)], tb


def build_list(f, current, part_ids, grps, empty_slots=()):
    """The parts the bike spawns with: the stock ones, with the chosen ones in place and chrome wherever it exists."""
    by_slot = {}
    for x in current:
        by_slot[f.slot(x) if x in f.part_ids else x] = x
    for x in part_ids:
        if x not in f.part_ids:
            sys.exit('part %08x does not exist in the base' % x)
        by_slot[f.slot(x)] = x
    for e in empty_slots:
        by_slot.pop(e, None)
    options = {}
    for n in sorted(f.part_ids):
        options.setdefault(f.slot(n), []).append(n)
    chromed, missing_list = [], []
    for e, x in list(by_slot.items()):
        grp = f.field_value(e, REGION) if e in f.where_ else 0
        if x not in f.part_ids or grp not in grps or not (src := f.finish(x)):
            continue
        if all(m in CHROME for m, _ in src.values()):
            chromed.append(e)
            continue
        ha = [n for n in options[e] if (k := f.finish(n)) and set(k) >= set(src) and all(m in CHROME and t == NO_TINT for m, t in k.values())]
        if ha:
            by_slot[e] = ha[0]
            chromed.append(e)
        else:
            missing_list.append('%08x' % e)
    return list(by_slot.values()), len(chromed), missing_list


RULE = 0xfc1c7000
ENTRY, OPTION, ORDER = 0x3aace08d, 0x6442e507, 0xb4e27fcc
PAINT_SLOTS = 0xfdb508cb, 0x96853611, 0x5a3d8325, 0xc22b0bd3      # the three colors and the paint finish
WHEEL = 0x5fbd8e4d       # "Rims": without a part here, the bike spawns with no wheels
NOTHING = 0x3adb3357       # joaat('null'): the slot stays empty
BLACK = bytes((1, 1, 1, 255))
CAPACITY, TREE = 30, 70  # how many slots the game's largest rule has, and the largest one including its parent rules
LISTS = 32, 48, 64, 88, 104, 128, 144, 160, 176, 192, 216


def rules(p):
    """[(block, start)] of the rules the game uses to draw the parts of each bike that spawns."""
    return [(b, o) for b, o in p.objects() if p.blocks[b][0] == RULE]


def read_rule(p, b, o):
    """(kit, parent rules, {slot: [(part, weight)]}, colors) of a spawn rule."""
    d = p.blocks[b][1]
    n, tb, to = p.target(d, o + 48, 0x5c)
    e = {}
    for i in range(n):
        q, ib, io = p.target(p.blocks[tb][1], to + 64 * i + 8, 0x5c)
        e[p.get(tb, to + 64 * i, 4)] = [struct.unpack_from('<If', p.blocks[ib][1], io + 8 * k) for k in range(q)]
    n, tb, to = p.target(d, o + 128, 0x5c)
    colors = [bytes(p.blocks[tb][1][to + 4 * i:to + 4 * i + 4]) for i in range(n)]
    n, tb, to = p.target(d, o + 32, 0x5c)
    return p.get(b, o + 12, 4), [p.get(tb, to + 4 * i, 4) for i in range(n)], e, colors


def rule_tree(f, n, done=()):
    """{slot: options} of a rule together with its parent rules."""
    p, b, o = f.where_[n]
    _, above, mine, _ = read_rule(p, b, o)
    r = {}
    for x in above:
        if x in f.where_ and x not in done:
            r.update(rule_tree(f, x, (*done, n)))
    return {**r, **mine}


def fix_rules(p, f, item_list, first_ones, kit, all_lists, names, empty_slots=()):
    """Makes every spawn rule give our parts. The game only uses the rules: it ignores the version's list.

    What goes in: the slots the stock rules draw, the chosen parts, and the ones few versions have. The others are what the
    bike already uses when no rule mentions them. The slots that the rules sometimes leave empty, and that our bike does not
    use, always stay empty; one of them hides the crash bar of the main model.
    """
    all_items, types, drawn = rules(p), {}, {}
    ours = {f.slot(x): x for x in item_list if x in f.part_ids}
    for b, o in all_items:
        if p.get(b, o + 12, 4) == kit:
            for e, which in rule_tree(f, p.name(b, o)).items():
                drawn.setdefault(e, set()).update(x for x, _ in which)
        # which block type holds the order of the options, the colors and the names of the parent rules
        _, tb, to = p.target(p.blocks[b][1], o + 48, 0x5c)
        _, ib, io = p.target(p.blocks[tb][1], to + 24, 0x5c)
        types['order'] = p.blocks[p.target(p.blocks[ib][1], io, 0x5c)[1]][0]
        for k, where_ in ('color', 128), ('above', 32):
            n, tb, _ = p.target(p.blocks[b][1], o + where_, 0x5c)
            if n:
                types[k] = p.blocks[tb][0]
    rare = [e for e, x in ours.items() if sum(x in l for l in all_lists) < len(all_lists) / 3]
    slots = list(dict.fromkeys([*map(f.slot, first_ones), *empty_slots, *PAINT_SLOTS, WHEEL, *(e for e, q in drawn.items() if NOTHING in q or e in ours), *rare]))
    if len(slots) > TREE:
        sys.exit('there are %d slots, and the largest rule in the game has %d' % (len(slots), TREE))

    def store(type_id, payload, n=1):
        i, k = p.alloc(type_id, payload, 16)
        return struct.pack('<2IQ', n, n, (i + 1) | k << 20)

    def entries(which):
        rows = b''
        for e in which:
            option = store(OPTION, struct.pack('<If', ours.get(e, NOTHING), 100))
            rows += struct.pack('<2I', e, 0) + option + store(ORDER, store(types['order'], b'\0')) + bytes(24)
        return store(ENTRY, rows, len(which))

    # what does not fit in one rule goes to new parent rules, in the format of one from the game
    grps = [slots[i:i + CAPACITY] for i in range(0, len(slots), CAPACITY)]
    q, b, o = next(f.where_[x] for b, o in all_items for x in read_rule(p, b, o)[1] if x in f.where_ and f.where_[x][0] is not p)
    model = bytearray(q.blocks[b][1][o:o + p.st[RULE][0]])
    for k in LISTS:
        model[k:k + 16] = bytes(16)
    added = []
    for which, name in zip(grps[1:], names):
        struct.pack_into('<I', model, 8, name)
        model[48:64] = entries(which)
        added.append(p.alloc(RULE, bytes(model), 16))
    names = names[:len(added)]
    for b, o in all_items:
        above, mine, color = store(types['above'], struct.pack('<%dI' % len(names), *names), len(names)), entries(grps[0]), store(types['color'], BLACK)
        d = p.blocks[b][1]
        struct.pack_into('<I', d, o + 12, kit)
        d[o + 32:o + 48], d[o + 48:o + 64], d[o + 128:o + 144] = above, mine, color
    p.add_objects(added)
    return len(all_items), len(slots), sum(e not in ours for e in slots), len(added)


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
    b, g, i = find_in_index(p, old_name) or sys.exit('the handlinginfo index does not have the base bike')
    d = p.blocks[b][1]
    if len(d) % GROUP or (n := len(d) // GROUP) & (n - 1):
        sys.exit('the handlinginfo index has another format')
    row = bytearray(d[g * GROUP + 16 + 32 * i:g * GROUP + 48 + 32 * i])
    struct.pack_into('<I', row, 0, new_name)
    d[g * GROUP + i] = 0x80
    d[g * GROUP + 16 + 32 * i:g * GROUP + 48 + 32 * i] = bytes(32)
    g = (new_name >> 7) & (n - 1)
    # 0x80 marks a free row
    i = next((i for i in range(16) if d[g * GROUP + i] == 0x80), None)
    if i is None:
        sys.exit('the handlinginfo index is full')
    d[g * GROUP + i] = new_name & 127
    d[g * GROUP + 16 + 32 * i:g * GROUP + 48 + 32 * i] = row


def full_name(p, b, o):
    """(block, start, text) of the name written in the bike record."""
    q = p.get(b, o + 8, 8)
    i, k = (q & 0xfffff) - 1, q >> 20
    d = p.blocks[i][1]
    return i, k, bytes(d[k:d.index(0, k)]).decode()


def tidy(d, old_name, new_name):
    """The model in whole 64 KB blocks, as the loader hands it to the game, and with the new name inside."""
    v, g = (x & ~15 for x in struct.unpack_from('<2I', d, 8))
    fv, fg = (x & 15 for x in struct.unpack_from('<2I', d, 8))
    payload, points = bytearray(d[16:16 + v]), bytes(d[16 + v:])
    if len(payload) != v or len(points) != g:
        sys.exit('model with a header this tool does not know')
    for end in (b'\0', b'.#ft\0'):
        a, b = old_name.encode() + end, new_name.encode() + end
        if len(b) > len(a):
            sys.exit('the new name can be at most as long as the base name')
        payload, n = re.subn(rb'(?<![a-z0-9_])' + re.escape(a), b.ljust(len(a), b'\0'), payload)
        if not n:
            sys.exit('name %s not found inside the model' % old_name)
    payload = bytearray(payload)
    mapping = struct.unpack_from('<Q', payload, 8)[0] - 0x50000000
    payload[mapping + 8:mapping + 10] = b'\1\1'
    payload += bytes(-v % 0x10000)
    points += bytes(-g % 0x10000)
    return struct.pack('<4s3I', d[:4], struct.unpack_from('<I', d, 4)[0], len(payload) | fv, len(points) | fg) + bytes(payload) + points


def remove_glass(m):
    """Shrinks the stock windshield to a point inside the headlight, because the number of vertices cannot change."""
    n = 0
    for p in m.pieces:
        q = p.points
        if q[:, 2].max() > .8:       # before the tall handlebar, nothing else on the bike goes above this height
            if q[:, 1].min() < .3 or q[:, 1].max() > .65 or q[:, 2].min() < .3:
                sys.exit('the tallest piece of the model is not just the windshield')
            p.points = np.tile([0, .6, .4], (len(q), 1))
            n += 1
    if not n:
        sys.exit('the stock windshield was not found')


def adjust(bike, m, level):
    """What changes in the main model because of the other parts: the stock windshield goes away, and what is attached to the handlebar goes up."""
    remove_glass(m)
    for x in bike['swap']:
        if x.startswith('heritage-tall-handlebar'):
            gta.load_recipe(x, 'follow')(m, level)


def new_meshes(c, x, folder):
    """Writes the mesh of the parts that have make_mesh() in place of the game's mesh. Returns whether the part is of that kind."""
    r = gta.load_recipe(x, '__dict__')
    if 'make_mesh' not in r:
        return False
    template = next(iter(gta.sheet(x)['levels'].values())).rsplit('/', 1)[0]
    models = []
    for end in r['FILES']:
        e = '%s/%s%s.zft' % (template, r['MODELS'], end)
        if not gta.original(x, e).is_file() and not (ok := gta.pull(c, x, e))[0]:
            sys.exit(ok[1])
        models.append(new_mesh.load(gta.original(x, e).with_suffix('').read_bytes()))
    usual_values = new_mesh.samples(models)
    for a in sorted(folder.glob('*.zft')):
        end = next(f for f in ('_hi', '_mid', '') if a.stem.endswith(f))
        d, tally = new_mesh.replace_mesh(a.read_bytes(), [r['make_mesh'](n) for n in r['FILES'][end]], usual_values)
        a.write_bytes(d)
        print('%s: new mesh, %s' % (a.name, ', '.join('%d vertices and %d triangles' % q for q in tally)))
    return True


def bike_body(bike, destination):
    """Copies the main model with the adjustments."""
    part = bike['body']
    for level, entry in gta.sheet(part)['levels'].items():
        m = Model.load(gta.remodeled(part, entry))
        adjust(bike, m, level)
        f = destination / (entry + '.glb')
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(m.bytes())


def main():
    sys.stdout.reconfigure(encoding='utf8')
    c, bike = gta.config(), json.loads((HERE / 'bike.json').read_text('utf8'))
    sys.path.insert(0, c['installer'])
    import game
    from hashes import joaat, name64
    from lists import loose
    from pso import Pso
    new_name, base = bike['name'], bike['base']
    installed_game = game.Game(c['game'], c['vicerpf'], gta.LOCAL / 'cache')
    raw_records = installed_game.records(base)
    reg = {k: Pso(v) for k, v in raw_records.items()}
    info = reg['vehicleinfo']
    f = Records(info, Pso(installed_game.table('common')), Pso(installed_game.table('merged')))

    versions = [(b, o) for b, o in info.objects() if info.blocks[b][0] == VERSION]
    b, o = next(x for x in versions if info.name(*x) == int(bike['factory_version'], 16))
    current, block = list_of(info, b, o)
    part_ids = [joaat(base + '_' + x) for x in bike['parts'].values()] + [int(x, 16) for k in ('tires', 'paint') for x in bike[k].values()]
    empty_slots = [int(x, 16) for x in bike['empty'].values()]
    item_list, n, missing_list = build_list(f, current, part_ids, {int(x, 16) for x in bike['chrome_groups'].values()}, empty_slots)
    print('%d standard parts, %d chromed regions; no chrome option: %s' % (len(item_list), n, ', '.join(missing_list) or 'none'))

    # own names for everything the base defines, otherwise the game would find two records with the same name
    names = {p.name(b, o) for p in reg.values() for b, o in p.objects()} - {0}
    n64 = name64(base), name64(new_name)
    swap = {x: joaat('%s_%08x' % (new_name, x)) for x in names}
    swap[joaat(base)] = joaat(new_name)
    swap[n64[0] & 0xffffffff] = n64[1] & 0xffffffff
    if len(set(swap.values())) != len(swap) or set(swap.values()) & set(f.where_):
        sys.exit('two records ended up with the same name')
    all_lists = [list_of(info, b, o)[0] for b, o in versions]
    # every stock version now has the same list
    for b, o in versions:
        q = info.alloc(info.blocks[block][0], struct.pack('<%dI' % len(item_list), *item_list), 16)
        struct.pack_into('<2IQ', info.blocks[b][1], o + 32, len(item_list), len(item_list), (q[0] + 1) | q[1] << 20)
    kits = {info.get(b, o + 16, 4) for b, o in versions}
    if len(kits) != 1:
        sys.exit('the stock versions use more than one kit')
    print('%d spawn rules with %d fixed slots, %d of them always empty; %d new parent rules' % fix_rules(
        info, f, item_list, part_ids, *kits, all_lists, [joaat('%s_regra_%d' % (new_name, i)) for i in range(1, 4)], empty_slots))
    for p in reg.values():
        for b, o, w in {q for x in p.objects() for q in p.walk(p.blocks[x[0]][0], *x)}:
            v = p.get(b, o, w)
            if w == 8 and v == n64[0]:
                p.put(b, o, 8, n64[1])
            elif w == 4 and v in swap:
                p.put(b, o, 4, swap[v])
    rename_in_index(reg['handlinginfo'], joaat(base), joaat(new_name))
    b, o = next(x for x in info.objects() if info.blocks[x[0]][0] == VEHICLE)
    info.put(b, o + SOUND, 4, joaat(base))
    i, k, text = full_name(info, b, o)
    if text != base or len(new_name) > len(base):
        sys.exit('the bike record has another full name: %s' % text)
    info.blocks[i][1][k:k + len(base)] = new_name.encode().ljust(len(base), b'\0')

    out_dir = gta.LOCAL / 'bikes' / new_name
    loose_dir = out_dir / 'loose'
    bike_body(bike, out_dir / 'body')
    for x in [bike['body'], *bike['swap']]:
        r = subprocess.run([str(c['vicerpf']), '--names', str(c['names']), 'mod', 'pack', '--loose', '-o', str(loose_dir / x), str(c['game']),
                            str(out_dir / 'body' if x == bike['body'] else gta.LOCAL / 'mods' / x)], capture_output=True)
        if r.returncode:
            sys.exit(r.stderr.decode('utf8', 'replace'))
        if new_meshes(c, x, loose_dir / x / 'stream'):
            continue
        for a in sorted((loose_dir / x / 'stream').glob('*_mid.zft')):
            def change(m, x=x):
                gta.load_recipe(x)(m, 'mid')
                if x == bike['body']:
                    adjust(bike, m, 'mid')
            d, n = lods.second(a.read_bytes(), change)
            a.write_bytes(d)
            print('%s: second level %s' % (a.name, 'with the same shape' if n else 'does not exist'))
        if 'HANDS' in (r := gta.load_recipe(x, '__dict__')):
            for a in sorted((loose_dir / x / 'stream').glob('*.zft')):
                a.write_bytes(grips.raise_grips(a.read_bytes(), r['HANDS']))
                print('%s: hand positions %d cm higher' % (a.name, round(r['HANDS'][2] * 100)))
        if mapping := gta.zone_swaps(x):
            for a in sorted((loose_dir / x / 'stream').glob('*.zft')):
                d, n = zones.replace_mesh(a.read_bytes(), mapping)
                if not n and a.stem.endswith(('_hi', '_mid')):     # from far away, some parts do not have the zone
                    sys.exit('%s: no zone to replace' % a.name)
                a.write_bytes(d)
                print('%s: %d vertices in another color zone' % (a.name, n))
    body = {x: tidy((loose_dir / bike['body'] / 'stream' / (base + x + '.zft')).read_bytes(), base + x, new_name + x) for x in ('', '_mid', '_hi')}
    for x in bike['swap']:
        for a in sorted((loose_dir / x / 'stream').glob('*.zft')):
            (out_dir / 'swap').mkdir(exist_ok=True)
            (out_dir / 'swap' / a.name).write_bytes(tidy(a.read_bytes(), a.stem, a.stem))
            print('replaces the game model:', a.name)
    from gta6 import Shell
    from psin import Psin
    mapping = Psin(installed_game.table('map'))
    root_ptr = mapping.at(mapping.root)
    where_, m = mapping.field(mapping.blocks[root_ptr[0]][0], root_ptr, 0xb411fa7e)
    row = next(a for a in (mapping.at(mapping.u64(x)) for x in mapping.items(where_, m[2])) if mapping.blocks[a[0]][0] == 0x35113883 and mapping.u64(a, 8) == n64[0])
    bounds = struct.unpack_from('<3f4x3f', mapping.rec(row), 80)
    Shell(body['_hi'])
    pack = dict(format=1, name=new_name, base=base, title=bike['title'], credit={}, handling={}, lamps={}, box=bounds)
    readme = '%s: new bike made from the game\'s %s. Spawn name: %s\n' % (bike['title'], base, new_name)
    out_file = out_dir / (new_name + '.bikepack')
    with zipfile.ZipFile(out_file, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('pack.json', json.dumps(pack, indent=1))
        z.writestr('README.txt', readme)
        for x, d in body.items():
            z.writestr('bike/%s%s.zft' % (new_name, x), d)
        for k, p in reg.items():
            z.writestr('bike/%s.zmt' % k, loose(p.build()))
    print('%s (%.1f MB)' % (out_file, out_file.stat().st_size / 1e6))


if __name__ == '__main__':
    main()