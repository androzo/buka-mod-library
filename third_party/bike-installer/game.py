"""The game's own files that are needed, read through the user's vicerpf and kept in a cache."""
import subprocess, os, json, hashlib, re
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
RECS = ('vehicleinfo', 'vehicleinfostr', 'hullinfo', 'handlinginfo', 'lights')
META, BIKES, GROUP = 'packs.rpf/packs/base/data/vehicles/vehicle_metadata.rpf/', 'levels.rpf/levels/americas/vehicles/vehicles_motorbikes.rpf/', 'vehicles_motorbikes'
TABLES = {'handling': 'data.rpf/data/vehiclehandling.zmt', 'common': META + 'common_vehicle.zmt', 'merged': META + 'lights_and_vehicleinfo.zmt', 'list': META + 'vehiclecontent.zmt', 'map': BIKES + GROUP + '.zmt'}
BASES = {'esskey': 'standard bike, upright', 'sfb1000': 'retro standard', 'zombieb': 'chopper, feet forward (hands may miss the grips)', 'nightblade2': 'long cruiser', 'sovereign107': 'heavy cruiser (hands may miss the grips)', 'avarus': 'low chopper', 'double': 'sports bike', 'carbonrs': 'sports bike', 'fcr': 'cafe racer', 'cliffhanger': 'street scrambler', 'enduro': 'light dual sport', 'sanchez': 'dirt bike', 'manchez': 'dirt bike', 'ragno': 'other', 'alvinov1': 'other', 'lectro': 'electric'}
BARS = ('sovereign107',)
FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


class Problem(Exception): pass


class Game:
    def __init__(s, folder, vicerpf, cache):
        s.folder, s.vicerpf = Path(folder), Path(vicerpf)
        if not (s.folder / 'data.rpf').is_file(): raise Problem('That is not the game folder: there is no data.rpf in it.')
        if not s.vicerpf.is_file(): raise Problem('vicerpf.exe was not found.')
        key = '%s|%s' % (s.folder.resolve(), ','.join('%d' % (s.folder / f).stat().st_size for f in ('data.rpf', 'packs.rpf', 'levels.rpf') if (s.folder / f).is_file())); s.cache = Path(cache) / hashlib.md5(key.lower().encode()).hexdigest()[:10]; s.cache.mkdir(parents=True, exist_ok=True); s.names(); s.mem = {}
    def names(s):
        n = set()
        for p in list(TABLES.values()) + [META + b + '/' + r + '.zmt' for b in BASES for r in RECS] + [BIKES + b + x + '.zft' for b in BASES for x in ('', '_hi', '_mid')] + [BIKES + b + '_handlebars_stock' + x + '.zft' for b in BARS for x in ('', '_hi', '_mid')]:
            for part in re.split(r'(?<=\.rpf)/', p): bare = part.split('.')[0]; n |= {part, bare, bare.rsplit('/', 1)[-1], part.rsplit('/', 1)[-1]}
        s.namefile = s.cache / 'names.txt'; s.namefile.write_text('\n'.join(sorted(n)), 'utf8')
    def read(s, path):
        """One entry's bytes, from the cache when it was read before."""
        if path in s.mem: return s.mem[path]
        f = s.cache / (path.split('.rpf/')[-1].replace('/', '__'))
        if not f.is_file():
            r = subprocess.run([str(s.vicerpf), '--names', str(s.namefile), 'cat', (s.folder / path).as_posix()], capture_output=True, creationflags=FLAGS, timeout=300)
            if r.returncode or not r.stdout: raise Problem('vicerpf could not read %s: %s' % (path.rsplit('/', 1)[-1], r.stderr.decode('utf8', 'replace').strip()[:300]))
            t = f.with_suffix('.tmp%d' % os.getpid()); t.write_bytes(r.stdout); os.replace(t, f)
        s.mem[path] = b = f.read_bytes(); return b
    def many(s, paths):
        with ThreadPoolExecutor(4) as x: return list(x.map(s.read, paths))
    def table(s, k): return s.read(TABLES[k])
    def models(s, b): return dict(zip(('_hi', '_mid', ''), s.many([BIKES + b + x + '.zft' for x in ('_hi', '_mid', '')])))
    def ambulance(s): return s.many([BIKES.split('vehicles_motorbikes')[0] + 'vehicles_ambulance.rpf/ambulance_mid.zft'])[0]
    def bars(s, b):
        """The handlebars of a base bike that has them as a separate part."""
        return dict(zip(('_hi', '_mid', ''), s.many([BIKES + b + '_handlebars_stock' + x + '.zft' for x in ('_hi', '_mid', '')]))) if b in BARS else None
    def records(s, b): return dict(zip(RECS, s.many([META + b + '/' + r + '.zmt' for r in RECS])))
