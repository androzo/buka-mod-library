"""Installs the pack in a test folder inside local/, as the installer would, and reads back what the game will read."""
import json
import shutil
import struct
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'tools'))
import gta  # noqa: E402
import numpy as np  # noqa: E402
import zft  # noqa: E402


def main():
    sys.stdout.reconfigure(encoding='utf8')
    c, bike = gta.config(), json.loads((HERE / 'bike.json').read_text('utf8'))
    sys.path.insert(0, c['installer'])
    from gta6 import GRIPS, Shell
    from hashes import joaat, name64
    from pso import Pso
    from shelf import Shelf
    name, out_dir = bike['name'], gta.LOCAL / 'bikes' / bike['name']
    problems = []

    def report(ok, text):
        print('  %s %s' % ('ok  ' if ok else 'ERROR', text))
        if not ok:
            problems.append(text)
    test = out_dir / 'test' / 'mods'
    if test.parent.exists():
        shutil.rmtree(test.parent)
    test.mkdir(parents=True)
    (test / 'carloader.dll').write_bytes(b'test')
    r = Shelf(dict(game=c['game'], vicerpf=c['vicerpf']), gta.LOCAL / 'cache').add(out_dir / (name + '.bikepack'), test, None)
    report(r['all'] == [name], 'the installer accepts the pack and writes the tables')
    folder = Path(r['folder'])
    levels = np.load(out_dir / 'smooth.npz')
    places = json.loads((out_dir / 'places.json').read_text())
    from build import images
    originals = images(bike)
    number, codes = 0, {}
    for x, goals in bike['levels'].items():
        raw = (folder / (name + x + '.zft')).read_bytes()
        v, g = (k & ~15 for k in struct.unpack_from('<2I', raw, 8))
        m = Shell(raw)
        who = name + (x or ' (far)')
        report(len(raw) == 16 + v + g and v % 0x10000 == 0 and g % 0x10000 == 0 and m.nv == v, who + ': size and header')
        report(b'vcpdbike' not in raw, who + ': no trace of the template name')
        for l in range(len(goals)):
            worst = radius = 0
            tallies = straight = True
            points, bones = [], set()
            for s in m.levels[l]:
                p, t = m.points_of(s), m.tris_of(s)
                straight &= not any(s.w[k] and s.off[k] % 4 for k in range(52))
                if np.ptp(p, axis=0).max() < .001:
                    continue
                n = zft.read_normals(m.raw_channel(s, 4).copy().view('<u4')[:, 0])
                f = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
                worst = max(worst, ((f * n[t].sum(1)).sum(1) < 0).mean())
                points.append(p[t].reshape(-1, 3))
                b = m.bones_of(s)
                bones |= {m.bone[k] for k in np.unique(b)}
                # each group must fit in the sphere the game uses to decide whether it shows
                ib = m.p(m.p(s.geo + 64))
                a = struct.unpack_from('<Q', m.raw, ib + 24)[0] - 0x60000000
                k, nt = struct.unpack_from('<H', m.G, a)[0], struct.unpack_from('<I', m.G, a + 4)[0]
                h = np.frombuffer(m.G, '<u2', 8 * k, a + 12).reshape(k, 8)
                tallies &= struct.unpack_from('<2HI', m.raw, m.p(s.geo + 64) + 8) == (k, nt, struct.unpack_from('<I', m.G, a + 8)[0] << 8 | 0x80)
                owner = np.frombuffer(m.G, '<u4', nt, a + 12 + 16 * k) >> 21
                xy = h[:, 4].astype(int) | h[:, 5].astype(int) << 16
                center = (np.stack([xy & 4095, xy >> 12 & 4095, (h[:, 6] & 4095).astype(int)], 1) - 2048) / 16
                d = np.linalg.norm(p[t] - center[owner][:, None], axis=2).max(1) - h[:, 1].copy().view('<f2')[owner]
                radius = max(radius, d.max())
            q = np.concatenate(points)
            correct = np.concatenate([levels[k][levels[k[:-1] + 't']].reshape(-1, 3) for k in levels.files if k.startswith('%d|' % number) and k.endswith('|p')])
            report(abs(len(q) - len(correct)) <= .02 * len(correct) + 3000, '%s level %d: %d triangles (the mesh has %d)' % (who, l, len(q) // 3, len(correct) // 3))
            if x:
                a, b = (np.unique(np.round(k, 3), axis=0) for k in (q, correct))
                report(abs(a.min(0) - b.min(0)).max() < .002 and abs(a.max(0) - b.max(0)).max() < .002, '%s level %d: same shape and place' % (who, l))
            report(not any(s.family in (0x4aa38282, 0x476ac73a) and not {m.bone[k] for k in np.unique(m.bones_of(s))} <= {'wheel_lf', 'wheel_lr'} and np.ptp(m.points_of(s), axis=0).max() > .001 for s in m.levels[l]), '%s level %d: nothing depends on the game tints' % (who, l))
            report(worst < .05, '%s level %d: faces turned outward (worst piece %.1f%% reversed)' % (who, l, 100 * worst))
            report(tallies, '%s level %d: both triangle counts are equal' % (who, l))
            report(straight, '%s level %d: vertex channels at multiples of 4 bytes' % (who, l))
            report(radius <= 0, '%s level %d: groups inside their spheres' % (who, l))
            report(not any('siren' in o for o in bones), '%s level %d: nothing on the siren lights' % (who, l))
            number += 1
        report(np.abs(m.world(m.id['seat_f']) - places['bones']['seat_f']).max() < 1e-3 and np.abs(m.world(m.id['headlight_l']) - places['bones']['headlight_l']).max() < 1e-3, who + ': seat and headlight in place')
        f = zft.Template(raw)
        for k, o in f.sheets.items():
            codes.setdefault(f.code(*k), set()).add(f.image(*k).tobytes())
        colors = [f.image(*k) for k in f.sheets if k[1] == 0]
        report(all(any(zft.reduce(i, c.shape[1], c.shape[0]).shape == c.shape and c.shape[0] >= 128 and np.abs(c[:, :, :3] - zft.reduce(i, c.shape[1], c.shape[0])[:, :, :3]).mean() < 6 for c in colors) for a, i in originals.items() if x or a not in ('decal', 'screen')), who + ': bike textures in the game order')
        forms = {h: o for o, _, h in m.shapes()}
        i = m.id['handlebars']
        e = 0
        for side in 'lr':
            world_pos = [np.array(struct.unpack_from('<3f', m.raw, forms[h] + 16)) @ np.linalg.inv(m.inv(i)[:3, :3]) + m.world(i) for h in GRIPS['hbgrip_' + side]]
            e = max(e, min(np.abs(p - places['grips'][side]).max() for p in world_pos))
        report(e < 1e-3, who + ': hands on the grips')
    report(all(len(v) == 1 for v in codes.values()), 'each texture code has a single image, in all three files')
    info = Pso((folder / 'vehicleinfo.zmt').read_bytes())
    has = {info.name(*x) for x in info.objects()}
    report(joaat('vcpdbike') not in has and any(True for _ in has), 'records with their own names')
    from build import find_in_index
    handling_rec = Pso((folder / 'handlinginfo.zmt').read_bytes())
    report(find_in_index(handling_rec, joaat(name)) and not find_in_index(handling_rec, joaat('vcpdbike')), 'handling index with the new name in the right place')
    rest = [k.name for k in folder.glob('*.zmt') for _, d, _ in Pso(k.read_bytes()).blocks if any(h in bytes(d) for h in (struct.pack('<I', joaat('vcpdbike')), struct.pack('<Q', name64('vcpdbike')), b'vcpdbike'))]
    report(not rest, 'no record keeps the template name %s' % (rest or ''))
    part_ids = {}
    for b, o in info.objects():
        if info.blocks[b][0] == 0x51019114:
            n, tb, to = info.target(info.blocks[b][1], o + 32, 0x5c)
            part_ids[tuple(info.get(tb, to + 4 * i, 4) for i in range(n))] = 1
    report(len(part_ids) == 1, 'all stock versions are the same')
    which = set(next(iter(part_ids)))
    from game import Game
    installed_game = Game(c['game'], c['vicerpf'], gta.LOCAL / 'cache')
    list_of, found_all = {}, set()
    for p in (info, Pso(installed_game.table('common')), Pso(installed_game.table('merged'))):      # the tints live in the game's common table
        for b, o in p.objects():
            if p.blocks[b][0] == 0x0caef606 and p.name(b, o) in which:
                found_all.add(p.name(b, o))
                list_of.setdefault(p.get(b, o + [h for h, _ in p.hashes(0x0caef606)][1], 4), p.name(b, o))
    report((list_of.get(0xfdb508cb), list_of.get(0x96853611)) == (0xcd483452, 0x7d72166d), 'stock black tint in the records')
    # an item without a record is only accepted if the game already has it that way on the Sovereign
    old_name = Pso(installed_game.records('sovereign107')['vehicleinfo'])
    its = set()
    for b, o in old_name.objects():
        if old_name.blocks[b][0] == 0x51019114:
            n, tb, to = old_name.target(old_name.blocks[b][1], o + 32, 0x5c)
            its |= {old_name.get(tb, to + 4 * i, 4) for i in range(n)}
    report(which - found_all <= its, 'every part in the list exists (%d that the game itself also leaves without a record)' % len(which - found_all))
    report(not {0xf7df3bd4, 0x2964c66a, 0x6bb95519} & set(list_of), 'no siren in the parts list')
    shutil.rmtree(test.parent)
    print('Pack: %s' % ('with %d error(s)' % len(problems) if problems else 'ok'))
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())