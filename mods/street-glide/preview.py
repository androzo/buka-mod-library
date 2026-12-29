"""3D page of the finished pack, read from the files that go into the game: local/preview/street-glide.html"""
import base64
import json
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'tools'))
import gta  # noqa: E402
import numpy as np  # noqa: E402
import zft  # noqa: E402


def colors(f, s):
    """The color of each vertex, from the texture stored in the file itself."""
    m = f.m
    if s.family in (0x4aa38282, 0x476ac73a):
        w = {m.bone[b] for b in np.unique(m.bones_of(s))}
        return np.tile([34, 34, 36] if w <= {'wheel_lf', 'wheel_lr'} else [255, 0, 255], (s.n, 1))
    if s.family == 0xfa9cc069:
        return np.tile([95, 120, 135], (s.n, 1))
    if s.family == 0x389206d1:
        names = np.array(m.bone)[m.bones_of(s)]
        return np.array([[190, 25, 20] if 'taillight' in n else [225, 130, 25] if 'indicator' in n else [215, 222, 228] for n in names])
    if (s.mat, 0) not in f.sheets:
        return np.tile([120, 120, 120], (s.n, 1))
    im = f.image(s.mat, 0)
    h, w = im.shape[:2]
    uv = m.raw_channel(s, 28).copy().view('<f4' if s.w[28] == 8 else '<f2').astype(float) % 1
    return im[(uv[:, 1] * h).astype(int) % h, (uv[:, 0] * w).astype(int) % w, :3]


def main():
    c, bike = gta.config(), json.loads((HERE / 'bike.json').read_text('utf8'))
    sys.path.insert(0, c['installer'])
    z = zipfile.ZipFile(gta.LOCAL / 'bikes' / bike['name'] / (bike['name'] + '.bikepack'))
    far = zft.Template(z.read('bike/%s.zft' % bike['name']))
    wheels = [s for s in far.levels[0] if {far.m.bone[b] for b in np.unique(far.m.bones_of(s))} == {'wheel_lf', 'wheel_lr'}]
    out_dir = []
    for title, x, l in (('Near', '_hi', 0), ('Mid 1', '_mid', 0), ('Mid 2', '_mid', 1), ('Far', '', 0)):
        f = far if not x else zft.Template(z.read('bike/%s%s.zft' % (bike['name'], x)))
        P, N, C, T, k = [], [], [], [], 0
        for g, s in [(f, s) for s in f.levels[l]] + ([(far, s) for s in wheels] if x else []):
            p, t = g.m.points_of(s), g.m.tris_of(s)
            if np.ptp(p, axis=0).max() < .001:
                continue
            P.append(p), N.append(zft.read_normals(g.m.raw_channel(s, 4).copy().view('<u4')[:, 0])), C.append(colors(g, s)), T.append(t + k)
            k += len(p)
        P, N, C, T = map(np.concatenate, (P, N, C, T))
        e = lambda a: base64.b64encode(a.tobytes()).decode()
        out_dir.append(dict(n=title, v=len(P), t=len(T), P=e((P * 16000).clip(-32767, 32767).round().astype('<i2')), N=e((N * 127).round().astype('i1')),
                         C=e(np.asarray(C).clip(0, 255).astype('u1')), I=e(T.astype('<u4'))))
    out_file = gta.LOCAL / 'preview' / 'street-glide.html'
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text((HERE / 'preview.html').read_text('utf8').replace('__M__', json.dumps(out_dir)), 'utf8')
    print(out_file, '%.1f MB' % (out_file.stat().st_size / 1e6), [q['t'] for q in out_dir])


if __name__ == '__main__':
    main()