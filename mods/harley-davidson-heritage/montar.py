"""Monta uma moto nova a partir de uma do jogo, sem mudar a original.

  python mods/harley-davidson-heritage/montar.py

Lê moto.json e escreve em local/motos/<nome>/: o pacote da moto (.bikepack) e os modelos que entram no lugar dos do jogo.
Nada é escrito na pasta do jogo nem na de mods.

Os leitores dos registros do jogo vêm do código do Bike Installer (GNU GPL v3), que não está neste repositório:
"instalador", em local/config.json, aponta para a pasta dele.
"""
import json
import re
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parents[1] / 'ferramentas'))
import gta  # noqa: E402
import malha_nova  # noqa: E402
import niveis  # noqa: E402
import numpy as np  # noqa: E402
import punhos  # noqa: E402
import zonas  # noqa: E402
from malha import Modelo  # noqa: E402

CARRO, VERSAO, PECA, COR_FIXA = 0xe59aa857, 0x51019114, 0x0caef606, 0xb94308f5
REGIAO, MATERIAL, TINTA = 0xca2065a9, 0x7a84e7bf, 0x2c89a8d2
CROMO, SEM_TINTA = {0xf63e35b8, 0xed929786, 0x9ff7793e}, 0x42725904
SOM = 176       # lugar do nome do som na ficha da moto: continua o da base


class Fichas:
    """Os registros de peças do jogo, procurados pelo código do nome."""

    def __init__(self, *registros):
        self.onde = {}
        for p in registros:
            for b, o in p.objects():
                self.onde.setdefault(p.name(b, o), (p, b, o))
        self.pecas = {n for n in self.onde if self.tipo(n) == PECA}

    def tipo(self, n):
        p, b, _ = self.onde[n]
        return p.blocks[b][0]

    def campo(self, n, nome):
        p, b, o = self.onde[n]
        return next((p.get(b, o + f[1], 4) for f in p.st[p.blocks[b][0]][1] if f[0] == nome), 0)

    def espaco(self, n):
        p, b, o = self.onde[n]
        return p.get(b, o + [h for h, _ in p.hashes(PECA)][1], 4)

    def acabamento(self, n):
        """{região: (material, tinta)} de uma peça de acabamento."""
        p, b, o = self.onde[n]
        r = [p.get(*q) for q in p.walk(PECA, b, o)][3:]
        return {self.campo(x, REGIAO): (self.campo(x, MATERIAL), self.campo(x, TINTA))
                for x in r if x in self.onde and self.tipo(x) == COR_FIXA}


def lista(p, b, o):
    n, tb, to = p.target(p.blocks[b][1], o + 32, 0x5c)
    return [p.get(tb, to + 4 * i, 4) for i in range(n)], tb


def montar_lista(f, atual, pecas, grupos, vazios=()):
    """As peças com que a moto nasce: as de fábrica, com as escolhidas no lugar e o cromo onde ele existe."""
    por = {}
    for x in atual:
        por[f.espaco(x) if x in f.pecas else x] = x
    for x in pecas:
        if x not in f.pecas:
            sys.exit('a peça %08x não existe na base' % x)
        por[f.espaco(x)] = x
    for e in vazios:
        por.pop(e, None)
    opcoes = {}
    for n in sorted(f.pecas):
        opcoes.setdefault(f.espaco(n), []).append(n)
    cromados, faltam = [], []
    for e, x in list(por.items()):
        grupo = f.campo(e, REGIAO) if e in f.onde else 0
        if x not in f.pecas or grupo not in grupos or not (de := f.acabamento(x)):
            continue
        if all(m in CROMO for m, _ in de.values()):
            cromados.append(e)
            continue
        ha = [n for n in opcoes[e] if (k := f.acabamento(n)) and set(k) >= set(de) and all(m in CROMO and t == SEM_TINTA for m, t in k.values())]
        if ha:
            por[e] = ha[0]
            cromados.append(e)
        else:
            faltam.append('%08x' % e)
    return list(por.values()), len(cromados), faltam


REGRA = 0xfc1c7000
ENTRADA, OPCAO, ORDEM = 0x3aace08d, 0x6442e507, 0xb4e27fcc
PINTURA = 0xfdb508cb, 0x96853611, 0x5a3d8325, 0xc22b0bd3      # as três cores e o acabamento da pintura
RODA = 0x5fbd8e4d       # "Rims": sem uma peça aqui, a moto nasce sem rodas
NADA = 0x3adb3357       # joaat('null'): o espaço fica vazio
PRETO = bytes((1, 1, 1, 255))
CABEM, ARVORE = 30, 70  # quantos espaços tem a maior regra do jogo, e a maior com as regras de cima dela
LISTAS = 32, 48, 64, 88, 104, 128, 144, 160, 176, 192, 216


def regras(p):
    """[(bloco, começo)] das regras com que o jogo sorteia as peças de cada moto que aparece."""
    return [(b, o) for b, o in p.objects() if p.blocks[b][0] == REGRA]


def ler_regra(p, b, o):
    """(kit, regras de cima, {espaço: [(peça, peso)]}, cores) de uma regra de sorteio."""
    d = p.blocks[b][1]
    n, tb, to = p.target(d, o + 48, 0x5c)
    e = {}
    for i in range(n):
        q, ib, io = p.target(p.blocks[tb][1], to + 64 * i + 8, 0x5c)
        e[p.get(tb, to + 64 * i, 4)] = [struct.unpack_from('<If', p.blocks[ib][1], io + 8 * k) for k in range(q)]
    n, tb, to = p.target(d, o + 128, 0x5c)
    cores = [bytes(p.blocks[tb][1][to + 4 * i:to + 4 * i + 4]) for i in range(n)]
    n, tb, to = p.target(d, o + 32, 0x5c)
    return p.get(b, o + 12, 4), [p.get(tb, to + 4 * i, 4) for i in range(n)], e, cores


def arvore(f, n, feitas=()):
    """{espaço: opções} de uma regra junto com as de cima dela."""
    p, b, o = f.onde[n]
    _, cima, meus, _ = ler_regra(p, b, o)
    r = {}
    for x in cima:
        if x in f.onde and x not in feitas:
            r.update(arvore(f, x, (*feitas, n)))
    return {**r, **meus}


def fixar_regras(p, f, itens, primeiras, kit, listas, nomes, vazios=()):
    """Faz toda regra de sorteio dar as nossas peças. O jogo só usa as regras: a lista da versão ele ignora.

    Entram os espaços que as regras de fábrica sorteiam, as peças escolhidas e as que poucas versões têm. As outras são as
    que a moto já usa quando nenhuma regra fala delas. Os espaços que as regras às vezes deixam vazios, e que a nossa moto
    não usa, ficam sempre vazios; um deles esconde o mata-cachorro do modelo principal.
    """
    todas, tipos, sorteados = regras(p), {}, {}
    nossos = {f.espaco(x): x for x in itens if x in f.pecas}
    for b, o in todas:
        if p.get(b, o + 12, 4) == kit:
            for e, quais in arvore(f, p.name(b, o)).items():
                sorteados.setdefault(e, set()).update(x for x, _ in quais)
        # em que tipo de bloco ficam a ordem das opções, as cores e os nomes das regras de cima
        _, tb, to = p.target(p.blocks[b][1], o + 48, 0x5c)
        _, ib, io = p.target(p.blocks[tb][1], to + 24, 0x5c)
        tipos['ordem'] = p.blocks[p.target(p.blocks[ib][1], io, 0x5c)[1]][0]
        for k, onde in ('cor', 128), ('cima', 32):
            n, tb, _ = p.target(p.blocks[b][1], o + onde, 0x5c)
            if n:
                tipos[k] = p.blocks[tb][0]
    raras = [e for e, x in nossos.items() if sum(x in l for l in listas) < len(listas) / 3]
    espacos = list(dict.fromkeys([*map(f.espaco, primeiras), *vazios, *PINTURA, RODA, *(e for e, q in sorteados.items() if NADA in q or e in nossos), *raras]))
    if len(espacos) > ARVORE:
        sys.exit('são %d espaços, e a maior regra do jogo tem %d' % (len(espacos), ARVORE))

    def guardar(tipo, dados, n=1):
        i, k = p.alloc(tipo, dados, 16)
        return struct.pack('<2IQ', n, n, (i + 1) | k << 20)

    def entradas(quais):
        linhas = b''
        for e in quais:
            opcao = guardar(OPCAO, struct.pack('<If', nossos.get(e, NADA), 100))
            linhas += struct.pack('<2I', e, 0) + opcao + guardar(ORDEM, guardar(tipos['ordem'], b'\0')) + bytes(24)
        return guardar(ENTRADA, linhas, len(quais))

    # o que não cabe numa regra vai para regras de cima, novas, no formato de uma do jogo
    grupos = [espacos[i:i + CABEM] for i in range(0, len(espacos), CABEM)]
    q, b, o = next(f.onde[x] for b, o in todas for x in ler_regra(p, b, o)[1] if x in f.onde and f.onde[x][0] is not p)
    modelo = bytearray(q.blocks[b][1][o:o + p.st[REGRA][0]])
    for k in LISTAS:
        modelo[k:k + 16] = bytes(16)
    novas = []
    for quais, nome in zip(grupos[1:], nomes):
        struct.pack_into('<I', modelo, 8, nome)
        modelo[48:64] = entradas(quais)
        novas.append(p.alloc(REGRA, bytes(modelo), 16))
    nomes = nomes[:len(novas)]
    for b, o in todas:
        cima, meus, cor = guardar(tipos['cima'], struct.pack('<%dI' % len(nomes), *nomes), len(nomes)), entradas(grupos[0]), guardar(tipos['cor'], PRETO)
        d = p.blocks[b][1]
        struct.pack_into('<I', d, o + 12, kit)
        d[o + 32:o + 48], d[o + 48:o + 64], d[o + 128:o + 144] = cima, meus, cor
    p.add_objects(novas)
    return len(todas), len(espacos), sum(e not in nossos for e in espacos), len(novas)


INDICE, GRUPO = 0x101, 528      # o índice de nomes do handlinginfo: grupos de 16 bytes de controle e 16 linhas de 32


def no_indice(p, nome):
    """(bloco, grupo, linha) do nome no índice, no lugar em que o jogo procura, ou None."""
    for b, (tipo, d, _) in enumerate(p.blocks):
        if tipo == INDICE:
            g = (nome >> 7) & (len(d) // GRUPO - 1)
            for i in range(16):
                if d[g * GRUPO + i] == nome & 127 and struct.unpack_from('<I', d, g * GRUPO + 16 + 32 * i)[0] == nome:
                    return b, g, i


def renomear_no_indice(p, velho, novo):
    """Troca um nome do índice. O código do nome diz em que grupo a linha fica; fora dele o jogo não acha a moto."""
    b, g, i = no_indice(p, velho) or sys.exit('o índice do handlinginfo não tem a moto da base')
    d = p.blocks[b][1]
    if len(d) % GRUPO or (n := len(d) // GRUPO) & (n - 1):
        sys.exit('o índice do handlinginfo tem outro formato')
    linha = bytearray(d[g * GRUPO + 16 + 32 * i:g * GRUPO + 48 + 32 * i])
    struct.pack_into('<I', linha, 0, novo)
    d[g * GRUPO + i] = 0x80
    d[g * GRUPO + 16 + 32 * i:g * GRUPO + 48 + 32 * i] = bytes(32)
    g = (novo >> 7) & (n - 1)
    # 0x80 marca uma linha vaga
    i = next((i for i in range(16) if d[g * GRUPO + i] == 0x80), None)
    if i is None:
        sys.exit('o índice do handlinginfo está cheio')
    d[g * GRUPO + i] = novo & 127
    d[g * GRUPO + 16 + 32 * i:g * GRUPO + 48 + 32 * i] = linha


def nome_por_extenso(p, b, o):
    """(bloco, começo, texto) do nome escrito na ficha da moto."""
    q = p.get(b, o + 8, 8)
    i, k = (q & 0xfffff) - 1, q >> 20
    d = p.blocks[i][1]
    return i, k, bytes(d[k:d.index(0, k)]).decode()


def arrumar(d, velho, novo):
    """O modelo em blocos inteiros de 64 KB, como o carregador entrega ao jogo, e com o nome novo por dentro."""
    v, g = (x & ~15 for x in struct.unpack_from('<2I', d, 8))
    fv, fg = (x & 15 for x in struct.unpack_from('<2I', d, 8))
    dados, pontos = bytearray(d[16:16 + v]), bytes(d[16 + v:])
    if len(dados) != v or len(pontos) != g:
        sys.exit('modelo com um cabeçalho que esta ferramenta não conhece')
    for fim in (b'\0', b'.#ft\0'):
        a, b = velho.encode() + fim, novo.encode() + fim
        if len(b) > len(a):
            sys.exit('o nome novo tem de ser no máximo tão comprido quanto o da base')
        dados, n = re.subn(rb'(?<![a-z0-9_])' + re.escape(a), b.ljust(len(a), b'\0'), dados)
        if not n:
            sys.exit('não achei o nome %s dentro do modelo' % velho)
    dados = bytearray(dados)
    mapa = struct.unpack_from('<Q', dados, 8)[0] - 0x50000000
    dados[mapa + 8:mapa + 10] = b'\1\1'
    dados += bytes(-v % 0x10000)
    pontos += bytes(-g % 0x10000)
    return struct.pack('<4s3I', d[:4], struct.unpack_from('<I', d, 4)[0], len(dados) | fv, len(pontos) | fg) + bytes(dados) + pontos


def tirar_vidro(m):
    """Encolhe o vidro de fábrica até um ponto dentro do farol, porque o número de vértices não pode mudar."""
    n = 0
    for p in m.partes:
        q = p.pontos
        if q[:, 2].max() > .8:       # antes do guidão alto, nada mais na moto passa dessa altura
            if q[:, 1].min() < .3 or q[:, 1].max() > .65 or q[:, 2].min() < .3:
                sys.exit('a parte mais alta do modelo não é só o vidro')
            p.pontos = np.tile([0, .6, .4], (len(q), 1))
            n += 1
    if not n:
        sys.exit('não achei o vidro de fábrica')


def ajustar(moto, m, nivel):
    """O que muda no modelo principal por causa das outras peças: o vidro de fábrica sai, e o que vai preso no guidão sobe."""
    tirar_vidro(m)
    for x in moto['troca']:
        if x.startswith('guidao'):
            gta.carregar(x, 'acompanhar')(m, nivel)


def malhas_novas(c, x, pasta):
    """Grava a malha das peças que têm nova() no lugar da malha do jogo. Devolve se a peça é desse tipo."""
    r = gta.carregar(x, '__dict__')
    if 'nova' not in r:
        return False
    molde = next(iter(gta.ficha(x)['niveis'].values())).rsplit('/', 1)[0]
    modelos = []
    for fim in r['ARQUIVOS']:
        e = '%s/%s%s.zft' % (molde, r['MODELOS'], fim)
        if not gta.original(x, e).is_file() and not (ok := gta.tirar(c, x, e))[0]:
            sys.exit(ok[1])
        modelos.append(malha_nova.abrir(gta.original(x, e).with_suffix('').read_bytes()))
    valores = malha_nova.amostras(modelos)
    for a in sorted(pasta.glob('*.zft')):
        fim = next(f for f in ('_hi', '_mid', '') if a.stem.endswith(f))
        d, conta = malha_nova.trocar(a.read_bytes(), [r['nova'](n) for n in r['ARQUIVOS'][fim]], valores)
        a.write_bytes(d)
        print('%s: malha nova, %s' % (a.name, ', '.join('%d vértices e %d triângulos' % q for q in conta)))
    return True


def corpo_da_moto(moto, destino):
    """Copia o modelo principal com os ajustes."""
    peca = moto['corpo']
    for nivel, entrada in gta.ficha(peca)['niveis'].items():
        m = Modelo.abrir(gta.modelado(peca, entrada))
        ajustar(moto, m, nivel)
        f = destino / (entrada + '.glb')
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(m.bytes())


def main():
    sys.stdout.reconfigure(encoding='utf8')
    c, moto = gta.config(), json.loads((AQUI / 'moto.json').read_text('utf8'))
    if 'instalador' not in c:
        sys.exit('Ponha em local/config.json o "instalador": a pasta com o código do Bike Installer.')
    sys.path.insert(0, c['instalador'])
    import game
    from hashes import joaat, name64
    from lists import loose
    from pso import Pso
    novo, base = moto['nome'], moto['base']
    jogo = game.Game(c['jogo'], c['vicerpf'], gta.LOCAL / 'cache')
    crus = jogo.records(base)
    reg = {k: Pso(v) for k, v in crus.items()}
    info = reg['vehicleinfo']
    f = Fichas(info, Pso(jogo.table('common')), Pso(jogo.table('merged')))

    versoes = [(b, o) for b, o in info.objects() if info.blocks[b][0] == VERSAO]
    b, o = next(x for x in versoes if info.name(*x) == int(moto['versao_de_fabrica'], 16))
    atual, bloco = lista(info, b, o)
    pecas = [joaat(base + '_' + x) for x in moto['pecas'].values()] + [int(x, 16) for k in ('pneus', 'pintura') for x in moto[k].values()]
    vazios = [int(x, 16) for x in moto['vazios'].values()]
    itens, n, faltam = montar_lista(f, atual, pecas, {int(x, 16) for x in moto['cromar'].values()}, vazios)
    print('%d peças de série, %d regiões cromadas; sem opção de cromo: %s' % (len(itens), n, ', '.join(faltam) or 'nenhuma'))

    # nomes próprios para tudo que a base define, senão o jogo acharia dois registros com o mesmo nome
    nomes = {p.name(b, o) for p in reg.values() for b, o in p.objects()} - {0}
    n64 = name64(base), name64(novo)
    troca = {x: joaat('%s_%08x' % (novo, x)) for x in nomes}
    troca[joaat(base)] = joaat(novo)
    troca[n64[0] & 0xffffffff] = n64[1] & 0xffffffff
    if len(set(troca.values())) != len(troca) or set(troca.values()) & set(f.onde):
        sys.exit('dois registros ficaram com o mesmo nome')
    listas = [lista(info, b, o)[0] for b, o in versoes]
    # toda versão de fábrica passa a ter a mesma lista
    for b, o in versoes:
        q = info.alloc(info.blocks[bloco][0], struct.pack('<%dI' % len(itens), *itens), 16)
        struct.pack_into('<2IQ', info.blocks[b][1], o + 32, len(itens), len(itens), (q[0] + 1) | q[1] << 20)
    kits = {info.get(b, o + 16, 4) for b, o in versoes}
    if len(kits) != 1:
        sys.exit('as versões de fábrica usam mais de um kit')
    print('%d regras de sorteio com %d espaços fixos, %d deles sempre vazios; %d regras novas de cima' % fixar_regras(
        info, f, itens, pecas, *kits, listas, [joaat('%s_regra_%d' % (novo, i)) for i in range(1, 4)], vazios))
    for p in reg.values():
        for b, o, w in {q for x in p.objects() for q in p.walk(p.blocks[x[0]][0], *x)}:
            v = p.get(b, o, w)
            if w == 8 and v == n64[0]:
                p.put(b, o, 8, n64[1])
            elif w == 4 and v in troca:
                p.put(b, o, 4, troca[v])
    renomear_no_indice(reg['handlinginfo'], joaat(base), joaat(novo))
    b, o = next(x for x in info.objects() if info.blocks[x[0]][0] == CARRO)
    info.put(b, o + SOM, 4, joaat(base))
    i, k, texto = nome_por_extenso(info, b, o)
    if texto != base or len(novo) > len(base):
        sys.exit('a ficha da moto tem outro nome por extenso: %s' % texto)
    info.blocks[i][1][k:k + len(base)] = novo.encode().ljust(len(base), b'\0')

    fora = gta.LOCAL / 'motos' / novo
    solto = fora / 'solto'
    corpo_da_moto(moto, fora / 'corpo')
    for x in [moto['corpo'], *moto['troca']]:
        r = subprocess.run([str(c['vicerpf']), '--names', str(c['nomes']), 'mod', 'pack', '--loose', '-o', str(solto / x), str(c['jogo']),
                            str(fora / 'corpo' if x == moto['corpo'] else gta.LOCAL / 'mods' / x)], capture_output=True)
        if r.returncode:
            sys.exit(r.stderr.decode('utf8', 'replace'))
        if malhas_novas(c, x, solto / x / 'stream'):
            continue
        for a in sorted((solto / x / 'stream').glob('*_mid.zft')):
            def fazer(m, x=x):
                gta.carregar(x)(m, 'médio')
                if x == moto['corpo']:
                    ajustar(moto, m, 'médio')
            d, n = niveis.segundo(a.read_bytes(), fazer)
            a.write_bytes(d)
            print('%s: segundo nível %s' % (a.name, 'com a mesma forma' if n else 'não existe'))
        if 'MAOS' in (r := gta.carregar(x, '__dict__')):
            for a in sorted((solto / x / 'stream').glob('*.zft')):
                a.write_bytes(punhos.subir(a.read_bytes(), r['MAOS']))
                print('%s: lugares das mãos %d cm mais altos' % (a.name, round(r['MAOS'][2] * 100)))
        if mapa := gta.troca_de_zonas(x):
            for a in sorted((solto / x / 'stream').glob('*.zft')):
                d, n = zonas.trocar(a.read_bytes(), mapa)
                if not n and a.stem.endswith(('_hi', '_mid')):     # de longe, algumas peças não têm a zona
                    sys.exit('%s: nenhuma zona para trocar' % a.name)
                a.write_bytes(d)
                print('%s: %d vértices em outra zona de cor' % (a.name, n))
    corpo = {x: arrumar((solto / moto['corpo'] / 'stream' / (base + x + '.zft')).read_bytes(), base + x, novo + x) for x in ('', '_mid', '_hi')}
    for x in moto['troca']:
        for a in sorted((solto / x / 'stream').glob('*.zft')):
            (fora / 'troca').mkdir(exist_ok=True)
            (fora / 'troca' / a.name).write_bytes(arrumar(a.read_bytes(), a.stem, a.stem))
            print('no lugar do modelo do jogo:', a.name)
    from gta6 import Shell
    from psin import Psin
    mapa = Psin(jogo.table('map'))
    raiz = mapa.at(mapa.root)
    onde, m = mapa.field(mapa.blocks[raiz[0]][0], raiz, 0xb411fa7e)
    linha = next(a for a in (mapa.at(mapa.u64(x)) for x in mapa.items(onde, m[2])) if mapa.blocks[a[0]][0] == 0x35113883 and mapa.u64(a, 8) == n64[0])
    caixa = struct.unpack_from('<3f4x3f', mapa.rec(linha), 80)
    Shell(corpo['_hi'])
    pack = dict(format=1, name=novo, base=base, title=moto['titulo'], credit={}, handling={}, lamps={}, box=caixa)
    leia = '%s: moto nova feita a partir da %s do jogo. Nome para chamar: %s\n' % (moto['titulo'], base, novo)
    arq = fora / (novo + '.bikepack')
    with zipfile.ZipFile(arq, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('pack.json', json.dumps(pack, indent=1))
        z.writestr('README.txt', leia)
        for x, d in corpo.items():
            z.writestr('bike/%s%s.zft' % (novo, x), d)
        for k, p in reg.items():
            z.writestr('bike/%s.zmt' % k, loose(p.build()))
    print('%s (%.1f MB)' % (arq, arq.stat().st_size / 1e6))


if __name__ == '__main__':
    main()