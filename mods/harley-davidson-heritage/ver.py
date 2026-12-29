"""Página 3D da moto montada, com as peças de série e as cores pedidas.

  python mods/harley-davidson-heritage/ver.py

As cores são postas à mão, pelo lugar de cada peça. Servem para ver a moto, não provam como o jogo a pinta.
"""
import base64
import collections
import json
import sys

import montar as mt
import gta
import malha_nova
import numpy as np

sys.path.insert(0, str(mt.AQUI.parents[1] / 'ferramentas'))
import catalogo as cat  # noqa: E402
from malha import Modelo  # noqa: E402

# o que as peças de série escondem no modelo principal (vem da ficha de cada peça no jogo)
SOME = {'exhaust_01_mtrbk_skinbone', 'exhaust_01_mtrbk_enginerev', 'windscreen_mount', 'windscreen', 'saddlebag_l', 'saddlebag_r', 'saddlestand'}
PINTURA = {2, 3, 4, 5}
QUADRO = {6}
CORES = {'seat': 'Preto fosco', 'fuel_tank': 'Preto brilhante', 'mudguard_f': 'Preto brilhante', 'mudguard_r': 'Preto brilhante',
         'swingarm_mesh': 'Preto brilhante', 'chassis': 'Preto brilhante'}
RODA = {'frente': .13 / .07, 'trás': .18 / .19}     # o vicerpf desenha a roda de outra versão da Sovereign, mais fina na frente
CRESCE = {'frente': .025, 'trás': .0125}     # ajuste de diâmetro que moto.json põe em cada roda
ARO = .66        # parte do raio que é aro, também de moto.json
LATERAL = .2675  # na malha do jogo, a lateral do pneu acaba neste raio; a White Wall III pinta ela toda
BORRACHA = ('cable', 'brake_cable', 'chain')


def cor_do_corpo(osso, codigo):
    if codigo in PINTURA or codigo in QUADRO:
        return 'Preto brilhante'
    if osso.startswith(BORRACHA):
        return 'Borracha'
    if osso.endswith('_glass'):
        return 'Vidro'
    return CORES.get(osso, 'Cromo')


def main():
    sys.stdout.reconfigure(encoding='utf8')
    c = gta.config()
    sys.path.insert(0, c['instalador'])
    from gta6 import Shell
    moto = json.loads((mt.AQUI / 'moto.json').read_text('utf8'))
    out = collections.defaultdict(list)
    codigos = collections.defaultdict(collections.Counter)

    def por(m, P, N, T):
        usados, t = np.unique(T, return_inverse=True)
        out[m].append((P[usados].astype('<f4'), N[usados].astype('<f4'), t.reshape(-1)))

    def partes(peca, arquivo):
        cru = gta.original(peca, arquivo)
        m = Modelo.abrir(cru if peca == cat.NOME else gta.modelado(peca, arquivo) if peca != moto['corpo'] else
                         gta.LOCAL / 'motos' / moto['nome'] / 'corpo' / (arquivo + '.glb'))
        t = {} if peca == cat.NOME else gta.troca_de_zonas(peca)
        return m, [None if k is None else np.array([t.get(int(q), q) for q in k]) for k in gta.codigos(peca, arquivo, m.partes)]

    corpo, z = partes(moto['corpo'], gta.ficha(moto['corpo'])['niveis']['perto'])
    casca = Shell((gta.LOCAL / 'motos' / moto['nome'] / 'solto' / moto['corpo'] / 'stream' / (moto['base'] + '_hi.zft')).read_bytes())
    sobra = list(casca.levels[0])
    for p, k in zip(corpo.partes, z):
        if np.ptp(p.pontos, axis=0).max() < .001:
            continue        # o vidro de fábrica, que montar.py encolheu
        s = next((s for s in sobra if s.n == len(p.pontos) and np.abs(casca.points_of(s) - p.pontos).max() < .01), None)
        if s is None:
            cod = k[p.triangulos[:, 0]].astype(int) if k is not None else np.full(len(p.triangulos), -1)
            codigos['roda %s' % p.pontos.mean(0).round(1)].update(cod.tolist())
            q = p.pontos[:, 1:]     # rodas: não têm osso próprio no modelo
            raio = np.linalg.norm(q - (q.min(0) + q.max(0)) / 2, axis=1)
            onde_fica = 'frente' if p.pontos[:, 1].mean() > 0 else 'trás'
            r, fora, meio = raio[p.triangulos], .32 + CRESCE[onde_fica] / 2, (q.min(0) + q.max(0)) / 2
            novo = raio * ARO * fora / .242 if raio.max() < .25 else np.interp(raio, [.238, .32], [.238 / .242 * ARO * fora, fora])
            eixo = np.column_stack([p.pontos[:, 0] * RODA[onde_fica], meio + (q - meio) * (novo / np.maximum(raio, 1e-6))[:, None]])
            branco = r.max(1) < LATERAL
            pneu = np.full(len(r), raio.max() > .25)
            for m, k in (('Faixa branca', pneu & branco), ('Borracha', pneu & ~branco), ('Cromo', ~pneu)):
                if k.any():
                    por(m, eixo, p.normais, p.triangulos[k])
            continue
        ossos = np.array(casca.bone, object)[casca.bones_of(s)[p.triangulos[:, 0]]]
        cod = k[p.triangulos[:, 0]].astype(int) if k is not None else np.full(len(ossos), -1)
        fica = ~np.isin(ossos.astype(str), list(SOME))
        for o, q, f in zip(ossos, cod, fica):
            if f:
                codigos[o][int(q)] += 1
        g = np.array([cor_do_corpo(o, q) if f else '' for o, q, f in zip(ossos, cod, fica)])
        for m in set(g) - {''}:
            por(m, p.pontos, p.normais, p.triangulos[g == m])
    onde = corpo.ossos()

    def peca(nome, arquivo, lugar, cor):
        m, z = partes(nome, arquivo)
        for p, k in zip(m.partes, z):
            cod = k[p.triangulos[:, 0]].astype(int) if k is not None else np.full(len(p.triangulos), -1)
            codigos[arquivo.split('/')[-1]].update(cod.tolist())
            g = np.array([cor(q) for q in cod])
            for x in set(g):
                por(x, p.pontos + lugar, p.normais, p.triangulos[g == x])

    jogo = lambda q: cat.ACABAMENTOS.get(q, 'Preto brilhante')
    guidao = next(x for x in moto['troca'] if x.startswith('guidao'))
    peca(guidao, gta.ficha(guidao)['niveis']['perto'], onde['handlebars_mod_attach'], lambda q: 'Borracha' if q == 43 else cat.ACABAMENTOS.get(q, 'Cromo'))
    novas = [x for x in moto['troca'] if 'nova' in gta.carregar(x, '__dict__')]
    for x in novas:         # malha nova: lida do arquivo que vai para o jogo
        P, N, T, z = malha_nova.ler(next((gta.LOCAL / 'motos' / moto['nome'] / 'solto' / x / 'stream').glob('*_hi.zft')).read_bytes())
        g = np.array([jogo(int(q)) for q in z[T[:, 0]]])
        for m in set(g):
            por(m, P, N, T[g == m])
    trocados = {gta.ficha(x)['niveis']['perto'] for x in moto['troca']}
    for x in moto['troca']:       # os ferros trocam a armação da Traseira 2
        if x == guidao or x in novas:
            continue
        peca(x, gta.ficha(x)['niveis']['perto'], 0, jogo)
    for x in moto['pecas'].values():
        if x in ('sissybar_allbk_02', cat.GUIDAO):
            continue
        arquivos, osso = next(v for v in cat.PECAS.values() if v[0][0] == x)
        cor = (lambda q: 'Cromo') if x.startswith('exhaust') else (lambda q: 'Vidro' if q == -1 else 'Cromo') if x.startswith('wind') else jogo
        for a in arquivos:
            if cat.entrada(a) in trocados:
                continue
            peca(cat.NOME, cat.entrada(a), onde[osso] if osso else 0, cor)
    for k, v in sorted(codigos.items(), key=lambda x: -sum(x[1].values()))[:26]:
        print('%-46s %s' % (k, v.most_common(9)))

    b64 = lambda x: base64.b64encode(x.tobytes()).decode()
    dados = []
    for m, l in sorted(out.items(), key=lambda x: x[0] == 'Vidro'):
        n = np.cumsum([0] + [len(p) for p, _, _ in l])
        P = np.concatenate([p for p, _, _ in l])
        dados.append(dict(q='antes', l='perto', m=m, t=None, p=b64(P), n=b64(np.concatenate([x for _, x, _ in l])),
                          i=b64(np.concatenate([t + a for (_, _, t), a in zip(l, n)]).astype('<u4')), u=b64(np.zeros((len(P), 2), '<f4'))))
    h = (mt.AQUI.parents[1] / 'ferramentas' / 'visualizador.html').read_text('utf8')
    for velho, novo in [('/*DADOS*/[]', json.dumps(dados)), ('{{NOME}}', moto['titulo']), ("const ACAB={", "const ACAB={'Faixa branca':[[.80,.79,.76],.6,0],'Vidro':[[.5,.55,.58],.05,0],"),
                        ('gl.uniform3fv(u.C,k);', "gl.uniform1f(u.A,m.m=='Vidro'?.28:alfa);gl.uniform3fv(u.C,k);"),
                        ('<fieldset><legend>Versão</legend>', '<fieldset hidden><legend>Versão</legend>'),
                        ('<fieldset><legend>Detalhe</legend>', '<fieldset hidden><legend>Detalhe</legend>'), ('Piloto:[-112,30]', 'Piloto:[-40,18]')]:
        if velho not in h:
            sys.exit('o visualizador mudou: não achei %s' % velho)
        h = h.replace(velho, novo)
    f = gta.LOCAL / 'ver' / (mt.AQUI.name + '.html')
    f.write_text(h, 'utf8')
    print('%s (%.1f MB)' % (f, len(h) / 1e6))


if __name__ == '__main__':
    main()