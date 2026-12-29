"""Página 3D do pacote pronto, lida dos arquivos que vão para o jogo: local/ver/street-glide.html"""
import base64
import json
import sys
import zipfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parents[1] / 'ferramentas'))
import gta  # noqa: E402
import numpy as np  # noqa: E402
import zft  # noqa: E402


def cores(f, s):
    """A cor de cada vértice, da textura gravada no próprio arquivo."""
    m = f.m
    if s.family in (0x4aa38282, 0x476ac73a):
        w = {m.bone[b] for b in np.unique(m.bones_of(s))}
        return np.tile([34, 34, 36] if w <= {'wheel_lf', 'wheel_lr'} else [255, 0, 255], (s.n, 1))
    if s.family == 0xfa9cc069:
        return np.tile([95, 120, 135], (s.n, 1))
    if s.family == 0x389206d1:
        nomes = np.array(m.bone)[m.bones_of(s)]
        return np.array([[190, 25, 20] if 'taillight' in n else [225, 130, 25] if 'indicator' in n else [215, 222, 228] for n in nomes])
    if (s.mat, 0) not in f.fichas:
        return np.tile([120, 120, 120], (s.n, 1))
    im = f.imagem(s.mat, 0)
    h, w = im.shape[:2]
    uv = m.raw_channel(s, 28).copy().view('<f4' if s.w[28] == 8 else '<f2').astype(float) % 1
    return im[(uv[:, 1] * h).astype(int) % h, (uv[:, 0] * w).astype(int) % w, :3]


def main():
    c, moto = gta.config(), json.loads((AQUI / 'moto.json').read_text('utf8'))
    sys.path.insert(0, c['instalador'])
    z = zipfile.ZipFile(gta.LOCAL / 'motos' / moto['nome'] / (moto['nome'] + '.bikepack'))
    longe = zft.Molde(z.read('bike/%s.zft' % moto['nome']))
    rodas = [s for s in longe.niveis[0] if {longe.m.bone[b] for b in np.unique(longe.m.bones_of(s))} == {'wheel_lf', 'wheel_lr'}]
    fora = []
    for titulo, x, l in (('De perto', '_hi', 0), ('Média 1', '_mid', 0), ('Média 2', '_mid', 1), ('Longe', '', 0)):
        f = longe if not x else zft.Molde(z.read('bike/%s%s.zft' % (moto['nome'], x)))
        P, N, C, T, k = [], [], [], [], 0
        for g, s in [(f, s) for s in f.niveis[l]] + ([(longe, s) for s in rodas] if x else []):
            p, t = g.m.points_of(s), g.m.tris_of(s)
            if np.ptp(p, axis=0).max() < .001:
                continue
            P.append(p), N.append(zft.ler_normais(g.m.raw_channel(s, 4).copy().view('<u4')[:, 0])), C.append(cores(g, s)), T.append(t + k)
            k += len(p)
        P, N, C, T = map(np.concatenate, (P, N, C, T))
        e = lambda a: base64.b64encode(a.tobytes()).decode()
        fora.append(dict(n=titulo, v=len(P), t=len(T), P=e((P * 16000).clip(-32767, 32767).round().astype('<i2')), N=e((N * 127).round().astype('i1')),
                         C=e(np.asarray(C).clip(0, 255).astype('u1')), I=e(T.astype('<u4'))))
    arq = gta.LOCAL / 'ver' / 'street-glide.html'
    arq.write_text((AQUI / 'ver.html').read_text('utf8').replace('__M__', json.dumps(fora)), 'utf8')
    print(arq, '%.1f MB' % (arq.stat().st_size / 1e6), [q['t'] for q in fora])


if __name__ == '__main__':
    main()