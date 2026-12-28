"""Página 3D com as peças de estrada que o jogo já tem para a Sovereign, e as nossas, cada uma montada na moto.

  python ferramentas/catalogo.py
"""
import base64
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import gta
import numpy as np
from malha import Modelo

BASE = 'levels.rpf/levels/americas/vehicles/vehicles_motorbikes.rpf/sovereign107'
NOME = 'catalogo-sovereign'
GUIDAO = 'handlebars_stock'
PROTETOR = 'mata-cachorro-sovereign'     # este não é um arquivo à parte: fica no modelo principal da moto
# nome na página: (arquivos, osso da moto em que a peça encaixa)
PECAS = {
    'Encosto novo': (['@encosto-touring-sovereign'], None),     # @ é uma peça de pecas/, já modelada
    'Traseira 1': (['rear_extras_tourbk_01', 'rear_extras_tourbk_01_frame'], None),
    'Traseira 2': (['rear_extras_tourbk_02', 'rear_extras_tourbk_02_frame'], None),
    'Traseira 3': (['rear_extras_allbk_01', 'rear_extras_allbk_01_frame'], None),
    'Encosto 1': (['sissybar_allbk_01'], None),
    'Encosto 2': (['sissybar_allbk_02'], None),
    'Encosto 3': (['sissybar_allbk_03'], None),
    'Para-brisa 1': (['windshield_tourbk_01'], 'windscreen_mount'),
    'Para-brisa 2': (['windshield_tourbk_02'], 'windscreen_mount'),
    'Protetor 2': (['sumpguard_allbk_02'], None),
    'Protetor 3': (['sumpguard_allbk_03'], None),
    'Protetor 6': (['sumpguard_allbk_06'], None),
    'Guidão': (['handlebars_tourbk_01'], 'handlebars_mod_attach'),
    'Escape 1': (['exhaust_tourbk_01'], None),
    'Escape 2': (['exhaust_tourbk_02'], None),
    'Garfo 1': (['forks_tourbk_01'], 'forks_mod_attach'),
    'Garfo 3': (['forks_tourbk_03'], 'forks_mod_attach'),
}
# só para a página; os que não estão aqui aparecem em cobre
ACABAMENTOS = {**dict.fromkeys([11, 12, 26, 42, 140, 142, 156, 157, 164], 'Cromo'), **dict.fromkeys([31, 44, 96], 'Metal polido'),
               **dict.fromkeys([9, 38, 45, 46, 49, 121, 194], 'Preto fosco'), 43: 'Borracha'}


def entrada(n):
    return BASE + ('_' + n if n else '') + '_hi.zft'


def main():
    sys.stdout.reconfigure(encoding='utf8')
    c = gta.config()
    arquivos = ['', GUIDAO] + [a for l, _ in PECAS.values() for a in l if a[0] != '@']
    falta = [a for a in arquivos if not gta.original(NOME, entrada(a)).is_file()]
    with ThreadPoolExecutor(6) as x:
        for a, (ok, msg) in zip(falta, x.map(lambda a: gta.tirar(c, NOME, entrada(a)), falta)):
            if not ok:
                sys.exit('%s: %s' % (a, msg))
    modelos = {a: Modelo.abrir(gta.original(NOME, entrada(a))) for a in arquivos}
    origem = {a: (NOME, entrada(a)) for a in arquivos}
    for a in [a for l, _ in PECAS.values() for a in l if a[0] == '@']:
        origem[a] = a[1:], gta.ficha(a[1:])['niveis']['perto']
        modelos[a] = Modelo.abrir(gta.modelado(*origem[a]))
    ossos = modelos[''].ossos()
    lo, hi = modelos[''].caixa
    centro = (lo + hi) / 2
    b64 = lambda x: base64.b64encode(x.tobytes()).decode()
    out = []

    def por(q, l, m, P, N, T):
        usados, t = np.unique(T, return_inverse=True)
        out.append(dict(q=q, l=l, m=m, t=None, p=b64(P[usados].astype('<f4')), n=b64(N[usados].astype('<f4')),
                        i=b64(t.astype('<u4')), u=b64(np.zeros((len(usados), 2), '<f4'))))

    def pintar(nome, p, z, T, onde, a0, b0):
        zoom = 1.5 / np.linalg.norm(b0 - a0)
        g = np.full(len(T), 'Outros', object) if z is None else np.array([ACABAMENTOS.get(int(k), 'A definir') for k in z[T[:, 0]]], object)
        for k in sorted(set(g)):
            por('antes', nome, k, p.pontos + onde, p.normais, T[g == k])
            por('depois', nome, k, (p.pontos - (a0 + b0) / 2) * zoom + centro, p.normais, T[g == k])

    novo = Modelo.abrir(gta.modelado(PROTETOR, gta.ficha(PROTETOR)['niveis']['perto']))
    prot = {'Mata-cachorro novo': [], 'Mata-cachorro': []}
    for p, n, z in zip(modelos[''].partes, novo.partes, gta.codigos('catalogo-sovereign', entrada(''), modelos[''].partes)):
        dele = np.zeros(len(p.pontos), bool)
        if (mudou := np.abs(p.pontos - n.pontos).max(1) > 1e-6).any():
            for k in p.soltas():
                if mudou[k].any():
                    dele |= k
        t = dele[p.triangulos[:, 0]]
        por('antes', '*', 'Moto', p.pontos, p.normais, p.triangulos[~t])
        if t.any():
            por('antes', '*m', 'Moto', p.pontos, p.normais, p.triangulos[t])
            prot['Mata-cachorro novo'].append((n, z, p.triangulos[t]))
            prot['Mata-cachorro'].append((p, z, p.triangulos[t]))
    for nome, l in prot.items():
        q = np.concatenate([p.pontos[np.unique(T)] for p, _, T in l])
        a0, b0 = q.min(0), q.max(0)
        print('%-18s %3.0f x %3.0f x %3.0f cm' % (nome, *(b0 - a0) * 100))
        for p, z, T in l:
            pintar(nome, p, z, T, 0, a0, b0)
    for p in modelos[GUIDAO].partes:     # o guidão de fábrica, que só some quando a peça é outro guidão
        por('antes', '*g', 'Moto', p.pontos + ossos['handlebars_mod_attach'], p.normais, p.triangulos)
    for nome, (l, osso) in PECAS.items():
        onde = ossos[osso] if osso else np.zeros(3)
        caixas = [modelos[a].caixa for a in l]
        a0, b0 = np.min([k[0] for k in caixas], 0), np.max([k[1] for k in caixas], 0)
        print('%-13s %3.0f x %3.0f x %3.0f cm' % (nome, *(b0 - a0) * 100))
        for a in l:
            m = modelos[a]
            for p, z in zip(m.partes, gta.codigos(*origem[a], m.partes)):
                pintar(nome, p, z, p.triangulos, onde, a0, b0)

    h = (Path(__file__).parent / 'visualizador.html').read_text('utf8')
    for velho, novo in [('/*DADOS*/[]', json.dumps(out)), ('{{NOME}}', 'Peças da Sovereign'),
                        ("[['antes','Original'],['depois','Novo'],['juntos','Juntos']]", "[['antes','Na moto'],['depois','Só a peça']]"),
                        ('<legend>Versão</legend>', '<legend>Mostrar</legend>'), ('<legend>Detalhe</legend>', '<legend>Peça</legend>'),
                        ('[...new Set(D.map(d=>d.l))]', "[...new Set(D.map(d=>d.l))].filter(l=>l[0]!='*')"),
                        ('m.l!=nivel||', "(m.l!=nivel&&m.l!='*'&&(m.l!='*g'||nivel=='Guidão')&&(m.l!='*m'||nivel.startsWith('Mata')))||"),
                        ('const ACAB={', "const ACAB={'Moto':[[.17,.18,.19],.6,0],'A definir':[[.42,.10,.03],.28,0],'Outros':[[.45,.50,.54],.3,0],"),
                        ('<p id="medida"></p>', '<p id="medida" hidden></p>'),
                        ("Piloto:[-112,30]", "Piloto:[-40,20]")]:
        if velho not in h:
            sys.exit('o visualizador mudou: não achei %s' % velho)
        h = h.replace(velho, novo)
    f = gta.LOCAL / 'ver' / (NOME + '.html')
    f.write_text(h, 'utf8')
    print('%s (%.1f MB)' % (f, len(h) / 1e6))


if __name__ == '__main__':
    main()
