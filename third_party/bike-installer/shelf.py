"""Bikes that are already made: puts a shared one next to the others in the mods folder, or takes one out.
Copyright (C) 2026. Free software under the GNU GPL v3 (see LICENSE.txt); file layouts learned from LCK Car Maker / Vehicle Forge and OpenSix (GPL-3.0)."""
import os, json, struct, re, shutil, traceback, zipfile
from pathlib import Path
import numpy as np
import game as G, gta6, lists as R
from hashes import joaat, name64
Problem = G.Problem
GEARS = '6fdd2f18/15add5ef'      # one ratio per gear, so a bike may have more or fewer than the one it is built on


def whole(f, b):
    f = Path(f); t = f.with_name(f.name + '.tmp'); t.write_bytes(b); os.replace(t, f)


def mods_folder(p):
    """The folder the loaders read: 'mods' itself, or the one in the folder given (Vodka: mods, LMB: bin/mods)."""
    p = Path(p)
    for q in (p, p / 'mods', p / 'bin' / 'mods'):
        if q.name.lower() == 'mods' and q.is_dir(): return q


def pack_files(name): return [name + x + '.zft' for x in ('', '_mid', '_hi')] + [k + '.zmt' for k in G.RECS]


def mover(lamps):
    """Moves each light spot as far as the lamp nearest to it was moved."""
    if not lamps: return lambda P: P
    a, d = np.array([v[0] for v in lamps.values()]), np.array([np.subtract(v[1], v[0]) for v in lamps.values()]); return lambda P: P + d[np.argmin(np.linalg.norm(P[:, None] - a[None], axis=2), 1)]


class Shelf:
    def __init__(s, config, data): s.data = Path(data); s.game = G.Game(config.get('game', ''), config.get('vicerpf', ''), s.data / 'cache'); s.table = R.Handling(s.game.table('handling'))
    def check_name(s, n):
        if not re.fullmatch(r'[a-z][a-z0-9_]{1,13}', n or ''): raise Problem('The spawn name needs 2 to 14 small letters, digits or _ and must start with a letter.')
        if joaat(n) in s.table.rows or struct.pack('<Q', name64(n)) in s.game.table('map'): raise Problem('The game already has a vehicle called %s. Pick another spawn name.' % n)
    def listed(s, new):
        out = []
        for d in sorted(p for p in Path(new).iterdir() if p.is_dir()) if Path(new).is_dir() else []:
            f = d / 'car.txt'
            if d.suffix in ('.new', '.old') or not f.is_file(): continue
            c = dict(l.split('=', 1) for l in f.read_text('utf8', 'replace').splitlines() if '=' in l); mine = d / 'bike.json'; out.append(dict(name=d.name.lower(), folder=str(d), title=c.get('title', d.name), donor=c.get('donor', '').lower(), group=c.get('group', '').lower(), mine=json.loads(mine.read_text('utf8')) if mine.is_file() else None))
        return out
    def tables(s, new):
        """The shared tables, written whole from the game's own with every new vehicle in the folder."""
        new = Path(new); cars = s.listed(new); files = {}
        if not cars:
            for f in ('vehiclehandling.zmt', 'vehiclelist.zmt', 'merged.zmt', G.GROUP + '.zmt'): (new / f).unlink(missing_ok=True)
            return []
        h = R.Handling(s.game.table('handling')); lst = s.game.table('list')
        for c in cars:
            if joaat(c['donor']) not in h.rows or not (Path(c['folder']) / 'vehicleinfo.zmt').is_file(): raise Problem('%s, made by another program, is not complete. Remove it there first.' % c['name'])
            h.add(c['donor'], c['name'], (c['mine'] or {}).get('handling') or {})
        files['vehiclehandling.zmt'] = h.build(); files['vehiclelist.zmt'] = R.vehicle_list(lst, 'esskey', [c['name'] for c in cars]); files['merged.zmt'] = R.loose(R.merge(s.game.table('merged'), [tuple((Path(c['folder']) / (r + '.zmt')).read_bytes() for r in ('vehicleinfo', 'lights')) for c in cars])); raw = s.game.table('map'); by = {}
        for c in cars:
            if c['group'] != G.GROUP: continue
            j = c['mine'] or {}; raw = R.asset_map(raw, c['donor'], {c['name']: (mover(j.get('lamps') or {}), j.get('box'))}); by[c['name']] = 1
        if by: files[G.GROUP + '.zmt'] = raw
        for f, b in files.items(): whole(new / f, b)
        return [c['name'] for c in cars]
    def place(s, mods):
        m = mods_folder(mods) if mods else None
        if m is None: raise Problem('That is not a mods folder. Pick the mods folder of Vodka, or the larp-more-better folder.')
        return m / 'carloader' / 'new'
    def state(s, mods):
        new = s.place(mods); m = new.parent.parent; return dict(folder=str(new), loader=(m / 'carloader.dll').is_file(), bikes=[dict(name=c['name'], title=c['title'], mine=bool(c['mine'])) for c in s.listed(new)])
    def ready_for(s, mods, name, loader):
        new = s.place(mods); dll = new.parent.parent / 'carloader.dll'
        if not dll.is_file():
            if not loader or not Path(loader).is_file(): raise Problem('Your mods folder has no carloader.dll, which add-on bikes need. Point to your own copy (it comes with Czft).')
        if len(str(new / name / (name + '_mid.zft'))) >= 240 or not str(new).isascii(): raise Problem('The path to your mods folder is too long or has letters the loader cannot read.')
        new.mkdir(parents=True, exist_ok=True); return new, dll
    def unpack(s, file):
        """Reads a .bikepack made by someone else and trusts nothing in it."""
        bad = Problem('This is not a .bikepack bike, or it is damaged.')
        try:
            with zipfile.ZipFile(file) as z:
                info = {i.filename: i for i in z.infolist()}
                if 'pack.json' not in info or info['pack.json'].file_size > 4 << 20 or sum(i.file_size for i in info.values()) > 400 << 20: raise bad
                p = json.loads(z.read('pack.json'))
                if not isinstance(p, dict): raise bad
                if p.get('format') != 1: raise Problem('This bike needs a newer version of this program.')
                name, base = p.get('name'), p.get('base')
                if not isinstance(name, str) or not re.fullmatch(r'[a-z][a-z0-9_]{1,13}', name) or base not in G.BASES: raise bad
                if set(info) != {'pack.json', 'README.txt'} | {'bike/' + f for f in pack_files(name)}: raise bad
                files = {f: z.read('bike/' + f) for f in pack_files(name)}
            have = s.table.values(base); num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool) and abs(x) < 1e7; h, l, b = p.get('handling') or {}, p.get('lamps') or {}, p.get('box')
            if any(k not in have or (not 3 <= len(x) <= 6 if k == GEARS else len(x) != len(have[k])) or not all(num(y) for y in x) for k, x in h.items()): raise bad
            sh = gta6.Shell(files[name + '_hi.zft'])
            if any(k not in sh.id or len(v) != 2 or any(len(q) != 3 or not all(num(y) for y in q) for q in v) for k, v in l.items()) or len(b) < 6 or not all(num(y) for y in b): raise bad
            want = {'wheel_lf', 'wheel_lr'}
            for x in ('', '_mid', '_hi'):
                if not want <= set(gta6.Shell(files[name + x + '.zft']).id): raise bad
            mine = s.game.records(base)
            for k in G.RECS:
                if not files[k + '.zmt'][:4] == R.loose(mine[k])[:4] or len(files[k + '.zmt']) > 8 << 20: raise bad
        except Problem: raise
        except Exception: traceback.print_exc(); raise bad
        c = p.get('credit') if isinstance(p.get('credit'), dict) else {}
        return dict(name=name, base=base, title=re.sub(r'\s+', ' ', str(p.get('title') or name)).strip()[:80], credit={k: str(c.get(k) or '')[:300] for k in ('author', 'source', 'license', 'by')}, handling=h, lamps=l, box=b), files
    def peek(s, file): return s.unpack(file)[0]
    def add(s, file, mods, loader=None):
        """Puts a shared bike next to the ones already there."""
        p, files = s.unpack(file); name = p['name']; s.check_name(name); new, dll = s.ready_for(mods, name, loader); d, t, old = new / name, new / (name + '.new'), new / (name + '.old')
        if d.exists() and not (d / 'bike.json').is_file(): raise Problem('There is already a vehicle called %s that this app did not make. Remove that one first.' % name)
        shutil.rmtree(t, ignore_errors=True); shutil.rmtree(old, ignore_errors=True); t.mkdir()
        try:
            for f, b in files.items(): (t / f).write_bytes(b)
            (t / 'bike.json').write_text(json.dumps(dict(made_by='shared', shared=True, options={}, facts={}, **p), indent=1), 'utf8'); (t / 'car.txt').write_text('group=%s\ndonor=%s\ntitle=%s\n' % (G.GROUP, p['base'], p['title']), 'utf8')
            if d.exists(): os.replace(d, old)
            os.replace(t, d); r = dict(name=name, title=p['title'], folder=str(d), all=s.tables(new))
        except BaseException:      # everything back as it was
            shutil.rmtree(t, ignore_errors=True)
            if old.exists(): shutil.rmtree(d, ignore_errors=True); os.replace(old, d)
            elif d.exists(): shutil.rmtree(d, ignore_errors=True)
            s.tables(new); raise
        shutil.rmtree(old, ignore_errors=True)
        if not dll.is_file(): shutil.copyfile(loader, dll); r['loader'] = True
        return r
    def remove(s, name, mods):
        new = s.place(mods); c = next((c for c in s.listed(new) if c['name'] == name and c['mine']), None)
        if c is None: raise Problem('That bike is not one of this app\'s.')
        shutil.rmtree(c['folder']); return s.tables(new)
