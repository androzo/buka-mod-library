"""Checks the bike's pack: installs it in a test mods folder, in local/, and reads back the tables the game would read.

  python mods/harley-davidson-heritage/check.py
"""
import collections
import shutil
import struct
import sys
import zipfile

import build as mt
import gta
import new_mesh
import numpy as np
import grips
import zones

GLASS = 0xfa9cc069     # material of the stock windshield


def main():
    sys.stdout.reconfigure(encoding='utf8')
    c, bike = gta.config(), mt.json.loads((mt.HERE / 'bike.json').read_text('utf8'))
    sys.path.insert(0, c['installer'])
    import shelf
    from gta6 import Shell
    from hashes import joaat, name64
    from pso import Pso
    new_name, base = bike['name'], bike['base']
    out_dir = gta.LOCAL / 'bikes' / new_name
    test = out_dir / 'test' / 'mods'
    shutil.rmtree(out_dir / 'test', ignore_errors=True)
    test.mkdir(parents=True)
    dummy = out_dir / 'test' / 'carloader.dll'
    dummy.write_bytes(b'test')
    rack = shelf.Shelf(dict(game=str(c['game']), vicerpf=str(c['vicerpf'])), gta.LOCAL / 'shelf')
    print('installed in the test:', rack.add(out_dir / (new_name + '.bikepack'), test, dummy)['all'])
    installed_game, failures = rack.game, []
    before, after = Pso(installed_game.table('merged')), Pso((test / 'carloader' / 'new' / 'merged.zmt').read_bytes())
    common = Pso(installed_game.table('common'))
    a, d = [[(p.blocks[b][0], p.name(b, o)) for b, o in p.objects()] for p in (before, after)]
    if d[:len(a)] != a:
        failures.append('the game table changed for the other bikes')
    content = lambda p, x: [p.get(*q) for q in p.walk(p.blocks[x[0]][0], *x)]
    if any(content(before, x) != content(after, y) for x, y in zip(before.objects(), after.objects())):
        failures.append('a record that already existed is different')
    mine = after.objects()[len(a):]
    old_ones = {p.name(b, o) for k in installed_game.records(base).values() for p in [Pso(k)] for b, o in p.objects()} - {0}
    everyone = {n for _, n in d} | {common.name(b, o) for b, o in common.objects()}
    rests = collections.Counter(v for x in mine for v in content(after, x) if v in old_ones or v == name64(base))
    if rests:
        failures.append('still points to the original: %s' % ['%08x' % x for x in rests])
    handling_rec = Pso((test / 'carloader' / 'new' / new_name / 'handlinginfo.zmt').read_bytes())
    in_place = mt.find_in_index(handling_rec, joaat(new_name)) and not mt.find_in_index(handling_rec, joaat(base))
    print('handling index with the new name:', bool(in_place))
    if not in_place:
        failures.append('the handlinginfo index does not have the new name in the right place')
    sheet = Pso((test / 'carloader' / 'new' / new_name / 'vehicleinfo.zmt').read_bytes())
    text = mt.full_name(sheet, *next(x for x in sheet.objects() if sheet.blocks[x[0]][0] == mt.VEHICLE))[2]
    print('full name:', text)
    if text != new_name:
        failures.append('the bike record still says %s' % text)
    f = mt.Records(after, common)
    versions = [x for x in mine if after.blocks[x[0]][0] == mt.VERSION]
    all_lists = [mt.list_of(after, *x)[0] for x in versions]
    if len({tuple(l) for l in all_lists}) != 1:
        failures.append('the versions are not all the same')
    l = all_lists[0]
    factory = {x for y in before.objects() if before.blocks[y[0]][0] == mt.VERSION for x in mt.list_of(before, *y)[0]}
    missing = [x for x in l if x not in everyone and x not in factory]     # the game itself mentions some that do not exist
    esp = collections.Counter(f.slot(x) for x in l if x in f.part_ids)
    if missing or max(esp.values()) > 1:
        failures.append('parts that do not exist %s, or a repeated slot' % ['%08x' % x for x in missing])
    expected = {f.slot(x): x for x in l if x in f.part_ids}
    kit = {after.get(b, o + 16, 4) for b, o in versions}
    own, loose_pieces, from_above = [], 0, []
    for b, o in mine:
        if after.blocks[b][0] == mt.RULE:
            (own if mt.read_rule(after, b, o)[0] else from_above).append((b, o))
    for b, o in own:
        k, above, mine_all, colors = mt.read_rule(after, b, o)
        e = mt.rule_tree(f, after.name(b, o))
        correct = all(len(v) == 1 and v[0][1] == 100 and v[0][0] == expected.get(s, mt.NOTHING) for s, v in e.items())
        all_items = all(v[0][0] != mt.NOTHING for v in (e.get(f.slot(joaat('%s_%08x' % (new_name, joaat(base + '_' + x)))), [(mt.NOTHING, 0)]) for x in bike['parts'].values()))
        filled = all(e.get(s, [(mt.NOTHING, 0)])[0][0] != mt.NOTHING for s in (mt.WHEEL, *mt.PAINT_SLOTS))
        above_ok = {*above} == {after.name(*x) for x in from_above} and len(mine_all) <= mt.CAPACITY
        vacant_ones = all(e.get(int(x, 16)) == [(mt.NOTHING, 100)] for x in bike['empty'].values())
        fixed = all(any(v[0][0] == int(x, 16) for v in e.values()) for x in bike['paint'].values())
        loose_pieces += not vacant_ones or not fixed or {k} != kit or not above_ok or not correct or not all_items or not filled or set(colors) != {mt.BLACK}
    print('spawn rules: %d, %d not as intended; each with %d slots, %d of them in the %d parent rules' % (len(own), loose_pieces, len(e), len(e) - len(mine_all), len(from_above)))
    if loose_pieces or len(own) != len(mt.rules(Pso(installed_game.records(base)['vehicleinfo']))):
        failures.append('the spawn rules do not always give our parts')
    for name, x in bike['parts'].items():
        ok = joaat('%s_%08x' % (new_name, joaat(base + '_' + x))) in l
        print('%-36s %s' % (name, 'built' if ok else 'MISSING'))
        if not ok:
            failures.append(name)
    for name, x in [*bike['tires'].items(), *bike['paint'].items()]:
        ok = int(x, 16) in l
        print('%-36s %s' % (name, 'built' if ok else 'MISSING'))
        if not ok:
            failures.append(name)
    b, o = next(x for x in mine if after.blocks[x[0]][0] == mt.VEHICLE)
    print('name %08x, sound of the base: %s' % (after.get(b, o + 172, 4), after.get(b, o + mt.SOUND, 4) == joaat(base)))
    with zipfile.ZipFile(out_dir / (new_name + '.bikepack')) as z:
        for x in ('_hi', '_mid', ''):
            m = Shell(z.read('bike/%s%s.zft' % (new_name, x)))
            n = [(int(m.tris_of(s).max()), s.n) for level in m.levels for s in level]
            if any(i >= j for i, j in n):
                failures.append('model %s: triangle outside the mesh' % x)
            glass = [np.ptp(m.points_of(s), axis=0).max() for level in m.levels for s in level if s.family == GLASS]
            if not glass or max(glass) > .001:
                failures.append('model %s: the stock windshield is still there' % x)
            print('model %-5s %3d pieces, %d vertices, %d bones' % (x or 'far', len(n), sum(j for _, j in n), len(m.bone)))
    for x in [bike['body'], *bike['swap']]:
        for old_name in gta.zone_swaps(x):
            for a in (out_dir / 'loose' / x / 'stream').glob('*.zft'):
                if zones.replace_mesh(a.read_bytes(), {old_name: old_name ^ 1})[1]:
                    failures.append('%s: color left over in zone %d' % (a.name, old_name))
    for x in bike['swap']:         # new mesh: the finished file is read back and compared with the drawing (vicerpf does not take a model that changes size)
        r = gta.load_recipe(x, '__dict__')
        for e in gta.sheet(x)['levels'].values() if 'HANDS' in r else ():
            a = out_dir / 'swap' / e.rsplit('/', 1)[1]
            src, target_pos = (grips.places(d) for d in (gta.original(x, e).with_suffix('').read_bytes(), a.read_bytes()))
            worst_error = max(np.abs(target_pos[q] - src[q] - r['HANDS']).max() for q in src)
            print('%s: %d hand positions, largest error %.3f mm' % (a.name, len(target_pos), worst_error * 1000))
            if len(target_pos) != 4 or worst_error > 1e-4:
                failures.append('%s: the hands do not follow the handlebar' % a.name)
        for a in sorted((out_dir / 'swap').glob('*.zft')) if 'make_mesh' in r else []:
            if not any(a.stem == e.rsplit('/', 1)[1][:-4] for e in gta.sheet(x)['levels'].values()):
                continue
            end = next(q for q in ('_hi', '_mid', '') if a.stem.endswith(q))
            for i, level in enumerate(r['FILES'][end]):
                P, N, T, z = new_mesh.parse(a.read_bytes(), i)
                wants = new_mesh.merge_verts(r['make_mesh'](level))
                if not new_mesh.attached(a.read_bytes(), i):
                    failures.append('%s, %s: the bone of each group is missing, and the part would look blurred' % (a.name, level))
                one, both = new_mesh.sizes(a.read_bytes(), i)
                if one != both or one[1] != len(T):
                    failures.append('%s, %s: the game would draw only a portion, %s and %s' % (a.name, level, one, both))
                worst_error = max(np.abs(np.sort(P[T].mean(1), 0) - np.sort(wants[0][wants[2]].mean(1), 0)).max(), np.abs(P - wants[0]).max())
                against = int(((np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]) * N[T].sum(1)).sum(1) < -1e-9).sum())
                print('%s, %s: %d triangles, largest error %.3f mm' % (a.name, level, len(T), worst_error * 1000))
                if len(T) != len(wants[2]) or worst_error > 1e-4 or against or not np.array_equal(z, wants[3]):
                    failures.append('%s, %s: the written mesh is not the drawn one (%d flipped faces)' % (a.name, level, against))
    g = {int(v, 16): k for k, v in bike['chrome_groups'].items()}
    tally = collections.defaultdict(collections.Counter)
    for x in l:
        if x in f.part_ids and (k := f.finish(x)):
            e = f.slot(x)
            for m, _ in k.values():
                tally[g.get(f.field_value(e, mt.REGION) if e in f.where_ else 0, 'other')]['chrome' if m in mt.CHROME else '%08x' % m] += 1
    for k, v in tally.items():
        print('  %-16s %s' % (k, dict(v)))
    if failures:
        sys.exit('did NOT pass:\n' + '\n'.join(failures))
    print('Pack: ok')


if __name__ == '__main__':
    main()