"""Passa a Street Glide do GTA V para partes por acabamento e por osso da moto do GTA VI, e grava em local/motos/<nome>/partes.npz."""
import json
import sys
from pathlib import Path


AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
LOCAL = RAIZ / 'local'
sys.path[:0] = [str(LOCAL / 'pylib'), str(RAIZ / 'ferramentas')]
import gtav  # noqa: E402
import numpy as np  # noqa: E402

# material da Street Glide -> acabamento; o que não está aqui não vai: placa e mostrador do GTA V, vidro repetido
ACABAMENTO = {1: 'aluminio', 13: 'aluminio', 28: 'aluminio', 2: 'plastico', 20: 'plastico', 22: 'plastico',
              3: 'preto', 4: 'motor', 8: 'tela', 24: 'motor', 38: 'preto', 39: 'preto',
              14: 'borracha', 17: 'borracha', 19: 'couro', 18: 'disco', 6: 'branco', 10: 'branco', 12: 'painel', 26: 'painel',
              7: 'relogios', 11: 'falantes', 9: 'espelho', 31: 'ambar', 32: 'vermelho', 30: 'farol', 36: 'lente', 34: 'vidro', 37: 'tinta',
              5: 'decalque', 23: 'decalque'}
TEXTURA = {'couro': 19, 'disco': 18, 'painel': 26, 'relogios': 7, 'tela': 8, 'falantes': 11, 'farol': 30, 'decalque': 5}
OSSO = {'swingarm': 'swingarm_mesh', 'handlebars': 'handlebars', 'forks_u': 'forks_u', 'misc_d': 'forks_u', 'misc_f': 'forks_u', 'dials': 'forks_u',
        'forks_l': 'forks_l_mesh', 'bikedisc_f': 'bikedisc_f', 'bikedisc_r': 'bikedisc_r', 'wheel_lf': 'bikedisc_f', 'wheel_lr': 'bikedisc_r',
        'headlight_l': 'forks_u', 'headlight_r': 'forks_u', 'indicator_lf': 'forks_u', 'indicator_rf': 'forks_u'}
LENTE = {'headlight_l': 'headlight_l_glass', 'headlight_r': 'headlight_l_glass', 'indicator_lf': 'indicator_lf_glass', 'indicator_rf': 'indicator_rf_glass',
         'indicator_lr': 'indicator_lr_glass', 'indicator_rr': 'indicator_rr_glass'}


def encaixe(moto, de, para):
    """Escala igual nos três eixos, e o deslocamento, que põem os dois eixos das rodas no lugar dos da moto do VI."""
    s = (para['frente'][1] - para['tras'][1]) / (de['wheel_lf'][1] - de['wheel_lr'][1])
    meio = (de['wheel_lf'] + de['wheel_lr']) / 2
    d = (np.array(para['frente']) + para['tras']) / 2 - s * meio
    d[0] = 0
    return s, d


# a antena de trás, em metros já na escala do VI: haste, ponta e as três peças do suporte, que só existem desse lado
ANTENA = np.array([[-.15, -1.26, .03], [-.12, -.97, .80]])


def sem_antena(p, t):
    """Os triângulos sem as peças soltas que cabem inteiras no lugar da antena, e quantas peças saíram."""
    _, w = np.unique(p.round(4), axis=0, return_inverse=True)
    f = w.ravel()[t]
    c = np.arange(f.max() + 1)
    while True:
        n, m = c.copy(), c[f].min(1)
        for j in range(3):
            np.minimum.at(n, f[:, j], m)
        n = n[n]
        if (n == c).all():
            break
        c = n
    peca = c[f[:, 0]]
    dentro = ((p >= ANTENA[0]) & (p <= ANTENA[1])).all(1)[t].all(1)
    sai = np.setdiff1d(peca[dentro], peca[~dentro])
    return t[~np.isin(peca, sai)], len(sai)


def main():
    sys.stdout.reconfigure(encoding='utf8')
    moto = json.loads((AQUI / 'moto.json').read_text('utf8'))
    m = gtav.Moto(next((LOCAL / 'origem' / 'street-glide').glob('*_hi.yft')))
    nomes, lugares = m.ossos()
    de = dict(zip(nomes, lugares))
    s, d = encaixe(moto, de, moto['rodas'])
    juntas = {}
    usados = set()
    for x in m.partes():
        a = ACABAMENTO.get(x['material'])
        if a is None:
            continue
        usados.add(x['material'])
        no = np.array(nomes)[x['osso']]
        vi = np.array([(LENTE.get(n, 'taillight_l_glass') if a == 'lente' else OSSO.get(n, 'bodyshell')) for n in no])
        dono = vi[x['t'][:, 0]]
        for o in np.unique(dono):
            t = x['t'][dono == o]
            u, k = np.unique(t, return_inverse=True)
            juntas.setdefault((a, str(o)), []).append((x['p'][u] * s + d, x['n'][u], x['uv'][u], k.reshape(-1, 3)))
        if a == 'farol':        # os piscas de trás não têm vidro próprio: usa a mesma forma, 2 mm para fora
            for n in ('indicator_lr', 'indicator_rr'):
                t = x['t'][np.isin(no[x['t'][:, 0]], ('indicator_lr', 'indicator_rr'))]
                t = t[(x['p'][t].mean(1)[:, 0] < 0) == (n == 'indicator_lr')]      # na moto do GTA V os lados estão trocados
                if len(t):
                    u, k = np.unique(t, return_inverse=True)
                    juntas.setdefault(('lente', n + '_glass'), []).append((x['p'][u] * s + d + .002 * x['n'][u], x['n'][u], x['uv'][u], k.reshape(-1, 3)))
    faltou = set(ACABAMENTO) - usados
    tirou = 0
    for k in (('plastico', 'bodyshell'), ('preto', 'bodyshell')):
        soma = np.cumsum([0] + [len(q[0]) for q in juntas[k]])
        p, n, uv = (np.concatenate([q[i] for q in juntas[k]]) for i in range(3))
        t, quantas = sem_antena(p, np.concatenate([q[3] + z for q, z in zip(juntas[k], soma)]))
        tirou += quantas
        u, i = np.unique(t, return_inverse=True)
        juntas[k] = [(p[u], n[u], uv[u], i.reshape(-1, 3))]
    if tirou != 5:
        raise SystemExit('a antena devia ter 5 peças; achei %d' % tirou)
    fora = {}
    for (a, o), l in juntas.items():
        soma = np.cumsum([0] + [len(q[0]) for q in l])
        n = np.concatenate([q[1] for q in l])
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
        for c, v in dict(p=np.concatenate([q[0] for q in l]), n=n, uv=np.concatenate([q[2] for q in l]), t=np.concatenate([q[3] + z for q, z in zip(l, soma)])).items():
            fora['%s|%s|%s' % (a, o, c)] = v
    pasta = LOCAL / 'motos' / moto['nome']
    pasta.mkdir(parents=True, exist_ok=True)
    np.savez(pasta / 'partes.npz', **fora)
    punho = {}
    for lado, sinal in (('l', -1), ('r', 1)):
        q = np.concatenate([v[0] for v in juntas['borracha', 'handlebars']])
        q = q[q[:, 0] * sinal > .25]
        punho[lado] = ((q.min(0) + q.max(0)) / 2).round(4).tolist()
    lugar = {n: (de[n] * s + d).round(4).tolist() for n in ('seat_f', 'seat_r', 'headlight_l', 'taillight_l', 'taillight_m', 'indicator_lf', 'indicator_rf', 'indicator_lr', 'indicator_rr')}
    if lugar['indicator_lr'][0] > 0:
        lugar['indicator_lr'], lugar['indicator_rr'] = lugar['indicator_rr'], lugar['indicator_lr']
    lugar['taillight_l'][0] = 0
    (pasta / 'lugares.json').write_text(json.dumps(dict(escala=s, desloca=d.tolist(), punhos=punho, ossos=lugar), indent=1))
    print('escala %.4f, desloca %s; sem uso: %s' % (s, d.round(4).tolist(), sorted(faltou) or 'nada'))
    print('punhos', punho, lugar)
    for a in sorted({k[0] for k in juntas}):
        print('  %-9s %6d triângulos' % (a, sum(len(q[3]) for k, l in juntas.items() if k[0] == a for q in l)), sorted(k[1] for k in juntas if k[0] == a))


if __name__ == '__main__':
    main()
