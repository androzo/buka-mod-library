"""Arredonda a chapa pintada e as peças da frente, que no GTA V são feitas de facetas de uns 6 cm: com sol baixo o jogo mostrou cada triângulo brilhando de um jeito.

  python mods/street-glide/alisar.py

Lê local/motos/stglide/niveis.npz e escreve lisos.npz. Só os dois níveis de perto mudam.
As arestas curvas são partidas ao meio e o ponto novo sai da curva que as normais das duas pontas pedem.
Quinas e bordas são partidas em linha reta, para não abrir frestas.
"""
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parents[1] / 'ferramentas'))
import gta  # noqa: E402
import numpy as np  # noqa: E402
import zft  # noqa: E402

FRENTE = ('handlebars', 'forks_u')       # guidão, espelhos e a parte de dentro da carenagem, que ficam na cara em primeira pessoa
# nível: (acabamentos, ossos, parte arestas que viram mais que isto em graus, e maiores que isto em metros, em até tantas voltas)
NIVEIS = {'0': [(('tinta',), None, 4, .010, 3), (('preto', 'plastico'), FRENTE, 8, .012, 2)],
          '1': [(('tinta',), None, 6, .015, 3), (('preto', 'plastico'), FRENTE, 10, .015, 2)]}


def partir(p, n, uv, t, angulo, menor):
    """Uma volta: devolve a malha com as arestas curvas partidas, e quantas foram."""
    _, lugar = np.unique(np.round(p * 1e5).astype(np.int64), axis=0, return_inverse=True)
    lugar = lugar.ravel()
    a, b = t[:, [0, 1, 2]].ravel(), t[:, [1, 2, 0]].ravel()        # aresta k do triângulo i fica em 3 * i + k
    vira = lugar[a] > lugar[b]
    a, b = np.where(vira, b, a), np.where(vira, a, b)
    M = lugar.max() + 1
    _, prim, qual, vezes = np.unique(lugar[a].astype(np.int64) * M + lugar[b], return_index=True, return_inverse=True, return_counts=True)
    qual = qual.ravel()
    lisa = vezes == 2
    for v in (a, b):        # os dois lados têm de concordar na normal, senão é quina
        lisa &= np.bincount(qual, (n[v] * n[v[prim]][qual]).sum(1) < .9998) == 0
    pa, pb, na, nb = p[a[prim]], p[b[prim]], n[a[prim]], n[b[prim]]
    d = pb - pa
    tam = np.linalg.norm(d, axis=1)
    giro = np.zeros(len(prim))
    np.maximum.at(giro, qual, np.degrees(np.arccos((n[a] * n[b]).sum(1).clip(-1, 1))))
    corta = (giro > angulo) & (tam > menor)
    if not corta.any():
        return p, n, uv, t, 0
    h = ((d * nb).sum(1) - (d * na).sum(1)) / 8        # a altura do arco que as duas normais pedem, com limite
    # um triângulo fininho viraria de lado: o limite é a altura do mais baixo dos que dividem a aresta
    lados = p[t[:, [1, 2, 0]]] - p[t]
    alto = np.linalg.norm(np.cross(lados[:, 0], lados[:, 1]), axis=1) / np.maximum(np.linalg.norm(lados, axis=2).max(1), 1e-12)
    teto = np.full(len(prim), np.inf)
    np.minimum.at(teto, qual, np.repeat(alto, 3))
    h = np.clip(h, -.09 * teto, .09 * teto)
    sobe = h[:, None] * zft.unir(na + nb)
    meio = (pa + pb) / 2 + np.where(lisa[:, None], sobe, 0)
    # um vértice novo por aresta e por par de vértices, para as emendas de textura continuarem
    onde = np.flatnonzero(corta[qual])
    par, pr, inv = np.unique(np.stack([a[onde], b[onde]], 1), axis=0, return_index=True, return_inverse=True)
    novo = np.full(len(a), -1)
    novo[onde] = len(p) + inv.ravel()
    p2 = np.concatenate([p, meio[qual[onde[pr]]]])
    n2 = np.concatenate([n, zft.unir(n[par[:, 0]] + n[par[:, 1]])])
    uv2 = np.concatenate([uv, (uv[par[:, 0]] + uv[par[:, 1]]) / 2])
    m = novo.reshape(-1, 3)
    fora = []
    for i, (x, e) in enumerate(zip(t.tolist(), m.tolist())):
        k = [q for q in range(3) if e[q] >= 0]
        if not k:
            fora.append(x)
        elif len(k) == 3:
            fora += [[x[0], e[0], e[2]], [e[0], x[1], e[1]], [e[2], e[1], x[2]], e]
        else:
            g = k[0] if len(k) == 1 else (3 - sum(k) + 1) % 3      # gira para a aresta partida ser a primeira, ou a inteira a última
            x, e = x[g:] + x[:g], e[g:] + e[:g]
            if len(k) == 1:
                fora += [[x[0], e[0], x[2]], [e[0], x[1], x[2]]]
            else:
                fora.append([e[0], x[1], e[1]])
                if ((p2[x[0]] - p2[e[1]]) ** 2).sum() < ((p2[e[0]] - p2[x[2]]) ** 2).sum():
                    fora += [[x[0], e[0], e[1]], [x[0], e[1], x[2]]]
                else:
                    fora += [[x[0], e[0], x[2]], [e[0], e[1], x[2]]]
    return p2, n2, uv2, np.array(fora), int(corta.sum())


def main():
    sys.stdout.reconfigure(encoding='utf8')
    pasta = gta.LOCAL / 'motos' / 'stglide'
    d = np.load(pasta / 'niveis.npz')
    fora = {k: d[k] for k in d.files}
    for nivel, regras in NIVEIS.items():
        for quais, ossos, angulo, menor, voltas in regras:
            antes = depois = 0
            for nome in [k[:-2] for k in d.files if k.endswith('|p')]:
                n, acabamento, osso = nome.split('|')
                if n != nivel or acabamento not in quais or ossos and osso not in ossos:
                    continue
                q = tuple(d[nome + '|' + c] for c in ('p', 'n', 'uv', 't'))
                tipos = [v.dtype for v in q]
                q = (q[0].astype(float), zft.unir(q[1].astype(float)), q[2].astype(float), q[3])
                antes += len(q[3])
                for _ in range(voltas):
                    *q, k = partir(*q, angulo, menor)
                    if not k:
                        break
                depois += len(q[3])
                fora.update({nome + '|' + c: v.astype(z) for c, v, z in zip(('p', 'n', 'uv', 't'), q, tipos)})
            print('nível %s, %s: de %d para %d triângulos' % (nivel, ' e '.join(quais), antes, depois))
    np.savez(pasta / 'lisos.npz', **fora)


if __name__ == '__main__':
    main()