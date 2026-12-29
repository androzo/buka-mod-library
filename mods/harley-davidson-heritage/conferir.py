"""Confere o pacote da moto: instala numa pasta de mods de teste, em local/, e relê as tabelas que o jogo leria.

  python mods/harley-davidson-heritage/conferir.py
"""
import collections
import shutil
import struct
import sys
import zipfile

import montar as mt
import gta
import malha_nova
import numpy as np
import punhos
import zonas

VIDRO = 0xfa9cc069     # material do para-brisa de fábrica


def main():
    sys.stdout.reconfigure(encoding='utf8')
    c, moto = gta.config(), mt.json.loads((mt.AQUI / 'moto.json').read_text('utf8'))
    sys.path.insert(0, c['instalador'])
    import shelf
    from gta6 import Shell
    from hashes import joaat, name64
    from pso import Pso
    novo, base = moto['nome'], moto['base']
    fora = gta.LOCAL / 'motos' / novo
    teste = fora / 'teste' / 'mods'
    shutil.rmtree(fora / 'teste', ignore_errors=True)
    teste.mkdir(parents=True)
    falso = fora / 'teste' / 'carloader.dll'
    falso.write_bytes(b'teste')
    estante = shelf.Shelf(dict(game=str(c['jogo']), vicerpf=str(c['vicerpf'])), gta.LOCAL / 'shelf')
    print('instalado no teste:', estante.add(fora / (novo + '.bikepack'), teste, falso)['all'])
    jogo, ruins = estante.game, []
    antes, depois = Pso(jogo.table('merged')), Pso((teste / 'carloader' / 'new' / 'merged.zmt').read_bytes())
    comum = Pso(jogo.table('common'))
    a, d = [[(p.blocks[b][0], p.name(b, o)) for b, o in p.objects()] for p in (antes, depois)]
    if d[:len(a)] != a:
        ruins.append('a tabela do jogo mudou para as outras motos')
    conteudo = lambda p, x: [p.get(*q) for q in p.walk(p.blocks[x[0]][0], *x)]
    if any(conteudo(antes, x) != conteudo(depois, y) for x, y in zip(antes.objects(), depois.objects())):
        ruins.append('um registro que já existia ficou diferente')
    meus = depois.objects()[len(a):]
    velhos = {p.name(b, o) for k in jogo.records(base).values() for p in [Pso(k)] for b, o in p.objects()} - {0}
    todos = {n for _, n in d} | {comum.name(b, o) for b, o in comum.objects()}
    restos = collections.Counter(v for x in meus for v in conteudo(depois, x) if v in velhos or v == name64(base))
    if restos:
        ruins.append('ainda aponta para a original: %s' % ['%08x' % x for x in restos])
    pilotagem = Pso((teste / 'carloader' / 'new' / novo / 'handlinginfo.zmt').read_bytes())
    no_lugar = mt.no_indice(pilotagem, joaat(novo)) and not mt.no_indice(pilotagem, joaat(base))
    print('índice da pilotagem com o nome novo:', bool(no_lugar))
    if not no_lugar:
        ruins.append('o índice do handlinginfo não tem o nome novo no lugar certo')
    ficha = Pso((teste / 'carloader' / 'new' / novo / 'vehicleinfo.zmt').read_bytes())
    texto = mt.nome_por_extenso(ficha, *next(x for x in ficha.objects() if ficha.blocks[x[0]][0] == mt.CARRO))[2]
    print('nome por extenso:', texto)
    if texto != novo:
        ruins.append('a ficha da moto ainda diz %s' % texto)
    f = mt.Fichas(depois, comum)
    versoes = [x for x in meus if depois.blocks[x[0]][0] == mt.VERSAO]
    listas = [mt.lista(depois, *x)[0] for x in versoes]
    if len({tuple(l) for l in listas}) != 1:
        ruins.append('as versões não ficaram iguais')
    l = listas[0]
    fabrica = {x for y in antes.objects() if antes.blocks[y[0]][0] == mt.VERSAO for x in mt.lista(antes, *y)[0]}
    falta = [x for x in l if x not in todos and x not in fabrica]     # o jogo já cita algumas que não existem
    esp = collections.Counter(f.espaco(x) for x in l if x in f.pecas)
    if falta or max(esp.values()) > 1:
        ruins.append('peças que não existem %s ou espaço repetido' % ['%08x' % x for x in falta])
    esperado = {f.espaco(x): x for x in l if x in f.pecas}
    kit = {depois.get(b, o + 16, 4) for b, o in versoes}
    minhas, soltas, de_cima = [], 0, []
    for b, o in meus:
        if depois.blocks[b][0] == mt.REGRA:
            (minhas if mt.ler_regra(depois, b, o)[0] else de_cima).append((b, o))
    for b, o in minhas:
        k, cima, meus_, cores = mt.ler_regra(depois, b, o)
        e = mt.arvore(f, depois.name(b, o))
        certo = all(len(v) == 1 and v[0][1] == 100 and v[0][0] == esperado.get(s, mt.NADA) for s, v in e.items())
        todas = all(v[0][0] != mt.NADA for v in (e.get(f.espaco(joaat('%s_%08x' % (novo, joaat(base + '_' + x)))), [(mt.NADA, 0)]) for x in moto['pecas'].values()))
        cheias = all(e.get(s, [(mt.NADA, 0)])[0][0] != mt.NADA for s in (mt.RODA, *mt.PINTURA))
        cima_ok = {*cima} == {depois.name(*x) for x in de_cima} and len(meus_) <= mt.CABEM
        vazias = all(e.get(int(x, 16)) == [(mt.NADA, 100)] for x in moto['vazios'].values())
        fixas = all(any(v[0][0] == int(x, 16) for v in e.values()) for x in moto['pintura'].values())
        soltas += not vazias or not fixas or {k} != kit or not cima_ok or not certo or not todas or not cheias or set(cores) != {mt.PRETO}
    print('regras de sorteio: %d, %d fora do combinado; cada uma com %d espaços, %d deles nas %d de cima' % (len(minhas), soltas, len(e), len(e) - len(meus_), len(de_cima)))
    if soltas or len(minhas) != len(mt.regras(Pso(jogo.records(base)['vehicleinfo']))):
        ruins.append('as regras de sorteio não dão sempre as nossas peças')
    for nome, x in moto['pecas'].items():
        ok = joaat('%s_%08x' % (novo, joaat(base + '_' + x))) in l
        print('%-36s %s' % (nome, 'montada' if ok else 'FALTA'))
        if not ok:
            ruins.append(nome)
    for nome, x in [*moto['pneus'].items(), *moto['pintura'].items()]:
        ok = int(x, 16) in l
        print('%-36s %s' % (nome, 'montada' if ok else 'FALTA'))
        if not ok:
            ruins.append(nome)
    b, o = next(x for x in meus if depois.blocks[x[0]][0] == mt.CARRO)
    print('nome %08x, som da base: %s' % (depois.get(b, o + 172, 4), depois.get(b, o + mt.SOM, 4) == joaat(base)))
    with zipfile.ZipFile(fora / (novo + '.bikepack')) as z:
        for x in ('_hi', '_mid', ''):
            m = Shell(z.read('bike/%s%s.zft' % (novo, x)))
            n = [(int(m.tris_of(s).max()), s.n) for nivel in m.levels for s in nivel]
            if any(i >= j for i, j in n):
                ruins.append('modelo %s: triângulo fora da malha' % x)
            vidro = [np.ptp(m.points_of(s), axis=0).max() for nivel in m.levels for s in nivel if s.family == VIDRO]
            if not vidro or max(vidro) > .001:
                ruins.append('modelo %s: o vidro de fábrica continua lá' % x)
            print('modelo %-5s %3d partes, %d vértices, %d ossos' % (x or 'longe', len(n), sum(j for _, j in n), len(m.bone)))
    for x in [moto['corpo'], *moto['troca']]:
        for velho in gta.troca_de_zonas(x):
            for a in (fora / 'solto' / x / 'stream').glob('*.zft'):
                if zonas.trocar(a.read_bytes(), {velho: velho ^ 1})[1]:
                    ruins.append('%s: sobrou cor na zona %d' % (a.name, velho))
    for x in moto['troca']:         # malha nova: o arquivo pronto é relido e comparado com o desenho (o vicerpf não aceita modelo que muda de tamanho)
        r = gta.carregar(x, '__dict__')
        for e in gta.ficha(x)['niveis'].values() if 'MAOS' in r else ():
            a = fora / 'troca' / e.rsplit('/', 1)[1]
            de, para = (punhos.lugares(d) for d in (gta.original(x, e).with_suffix('').read_bytes(), a.read_bytes()))
            erro = max(np.abs(para[q] - de[q] - r['MAOS']).max() for q in de)
            print('%s: %d lugares das mãos, erro máximo %.3f mm' % (a.name, len(para), erro * 1000))
            if len(para) != 4 or erro > 1e-4:
                ruins.append('%s: as mãos não acompanham o guidão' % a.name)
        for a in sorted((fora / 'troca').glob('*.zft')) if 'nova' in r else []:
            if not any(a.stem == e.rsplit('/', 1)[1][:-4] for e in gta.ficha(x)['niveis'].values()):
                continue
            fim = next(q for q in ('_hi', '_mid', '') if a.stem.endswith(q))
            for i, nivel in enumerate(r['ARQUIVOS'][fim]):
                P, N, T, z = malha_nova.ler(a.read_bytes(), i)
                quer = malha_nova.juntar(r['nova'](nivel))
                if not malha_nova.presa(a.read_bytes(), i):
                    ruins.append('%s, %s: falta o osso de cada grupo, e a peça sairia borrada' % (a.name, nivel))
                um, dois = malha_nova.tamanhos(a.read_bytes(), i)
                if um != dois or um[1] != len(T):
                    ruins.append('%s, %s: o jogo desenharia só um pedaço, %s e %s' % (a.name, nivel, um, dois))
                erro = max(np.abs(np.sort(P[T].mean(1), 0) - np.sort(quer[0][quer[2]].mean(1), 0)).max(), np.abs(P - quer[0]).max())
                contra = int(((np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]) * N[T].sum(1)).sum(1) < -1e-9).sum())
                print('%s, %s: %d triângulos, erro máximo %.3f mm' % (a.name, nivel, len(T), erro * 1000))
                if len(T) != len(quer[2]) or erro > 1e-4 or contra or not np.array_equal(z, quer[3]):
                    ruins.append('%s, %s: a malha gravada não é a desenhada (%d faces viradas)' % (a.name, nivel, contra))
    g = {int(v, 16): k for k, v in moto['cromar'].items()}
    conta = collections.defaultdict(collections.Counter)
    for x in l:
        if x in f.pecas and (k := f.acabamento(x)):
            e = f.espaco(x)
            for m, _ in k.values():
                conta[g.get(f.campo(e, mt.REGIAO) if e in f.onde else 0, 'outros')]['cromo' if m in mt.CROMO else '%08x' % m] += 1
    for k, v in conta.items():
        print('  %-16s %s' % (k, dict(v)))
    if ruins:
        sys.exit('NÃO passou:\n' + '\n'.join(ruins))
    print('Pacote: ok')


if __name__ == '__main__':
    main()