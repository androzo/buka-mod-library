"""Monta a Street Glide como moto nova do GTA VI, sem mudar nenhuma do jogo.

  python mods/street-glide/preparar.py
  blender --background --factory-startup --python mods/street-glide/reduzir.py -- local/motos/stglide/partes.npz local/motos/stglide/niveis.npz 75000 22000 9000
  python mods/street-glide/alisar.py
  python mods/street-glide/montar.py

Escreve local/motos/stglide/stglide.bikepack. Nada é escrito na pasta do jogo nem na de mods.
O molde é um pacote de moto que já funciona no jogo: dele ficam o esqueleto, a física, os materiais e as fichas; a malha dele sai.
"""
import json
import re
import struct
import sys
import zipfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parents[1] / 'ferramentas'))
import gta  # noqa: E402
import gtav  # noqa: E402
import numpy as np  # noqa: E402
import zft  # noqa: E402
from preparar import TEXTURA  # noqa: E402

VERSAO, PECA, CARRO, SOM = 0x51019114, 0x0caef606, 0xe59aa857, 176
# acabamento -> (cor de 0 a 255, aspereza, metal); cor None = textura da própria moto
# e o material do molde (no _hi). Os pretos seguem o da VCPD, que ficou bom no jogo: 39 de 255, aspereza 0,30
ACABAMENTOS = {
    'tinta': ((38, 38, 40), .22, 0, 23),       # as tintas do jogo não pegam em moto nova: a carenagem saiu branca
    'aluminio': ((176, 177, 180), .30, 1, 24), 'preto': ((40, 40, 41), .32, 0, 39), 'motor': ((62, 62, 64), .46, 0, 17),
    'plastico': ((56, 56, 57), .60, 0, 18), 'borracha': ((46, 46, 47), .85, 0, 32), 'branco': ((232, 232, 230), .40, 0, 43),
    'espelho': ((225, 227, 230), .04, 1, 52), 'ambar': ((230, 125, 12), .20, 0, 47), 'vermelho': ((150, 8, 8), .20, 0, 49),
    'couro': (None, .60, 0, 42), 'disco': (None, .40, 1, 45), 'painel': (None, .30, 0, 31), 'relogios': (None, .30, 0, 40),
    'falantes': (None, .60, 0, 33), 'farol': (None, .22, 0, 36), 'tela': (None, .30, 0, 34)}
GRANDE = {'relogios': (1024, 1024), 'painel': (512, 512)}
MAIOR = 40000       # triângulos por geometria, para os índices caberem em 16 bits


def imagens(moto):
    pasta = gta.LOCAL / 'origem' / 'street-glide'
    m = gtav.Moto(next(pasta.glob('*_hi.yft')))
    t = gtav.texturas(next(pasta.glob('*.ytd')))
    fora = {a: t[m.materiais()[i][0]]() for a, i in TEXTURA.items()}
    fora['couro'][:, :, :3] = (fora['couro'][:, :, :3] * 1.7).clip(0, 255)       # o couro do GTA V some no escuro do VI
    return fora


def pedacos(p, n, uv, t, osso):
    """A malha em pedaços que cabem numa geometria."""
    for k in range(0, len(t), MAIOR):
        u, i = np.unique(t[k:k + MAIOR], return_inverse=True)
        yield p[u], n[u], uv[u], osso[u], i.reshape(-1, 3)


def reunir(d, nivel, acabamento, m):
    """As partes de um acabamento num nível, com o osso de cada vértice."""
    P, N, U, T, O, k = [], [], [], [], [], 0
    for nome in sorted({x.rsplit('|', 1)[0] for x in d.files if x.startswith('%d|%s|' % (nivel, acabamento))}):
        p, n, uv, t = (d[nome + '|' + c] for c in ('p', 'n', 'uv', 't'))
        P.append(p), N.append(n), U.append(uv), T.append(t + k), O.append(np.full(len(p), m.id[nome.split('|')[2]]))
        k += len(p)
    return tuple(np.concatenate(x) for x in (P, N, U, T, O)) if P else None


def modelo(dados, niveis, numeros, imagem, lugares, codigos):
    """Um .zft do molde com a malha da Street Glide. numeros: quais níveis reduzidos vão em cada nível do arquivo."""
    f = zft.Molde(dados)
    m = f.m
    pequena = len(numeros) == 1 and numeros[0] == 3
    # O mesmo acabamento usa em todos os arquivos o material com o mesmo código de textura. No molde, cada código tem uma imagem só;
    # suspeita (sem prova no jogo): com duas imagens no mesmo código, o jogo pode mostrar a de longe também de perto.
    # De longe a tela do painel não tem material próprio e vai com as peças pretas.
    aqui = {f.codigo(i, 3): i for i in f.livres()}
    qual = {a: aqui[codigos[x[3]]] for a, x in ACABAMENTOS.items() if codigos[x[3]] in aqui}
    if set(ACABAMENTOS) - set(qual) - ({'tela'} if pequena else set()):
        raise SystemExit('o molde não tem materiais que cheguem')
    for a, i in qual.items():
        cor, aspera, metal, _ = ACABAMENTOS[a]
        w, h = (128, 128) if pequena else GRANDE.get(a, (512, 512))
        f.textura(i, 0, zft.reduzir(imagem[a], w, h) if cor is None else cor)
        f.textura(i, 3, (255, 255 * aspera, 255 * metal))
    decalque = f.livres(balde=3, espacos=(0,))
    decalque = next((i for i in decalque if m.raw[f.fichas[i, 0] + 63] == zft.BC3), None)
    if decalque is not None:
        f.textura(decalque, 0, zft.reduzir(imagem['decalque'], 512, 512))
    conta = []
    for l, nivel in enumerate(numeros):
        secoes = f.niveis[l]
        fila = [s for s in secoes if s.family == 0x5a693bbe and s.bucket == 0]
        soma = 0

        def por(s, material, q, canais=None, sem_uv=False):
            f.malha(s, material, q[0], q[1], None if sem_uv else q[2], q[3], q[4], canais)
            return len(q[4])

        for a, i in qual.items():
            for b in [a] + [b for b in ACABAMENTOS if a == 'preto' and b not in qual]:
                if q := reunir(niveis, nivel, b, m):
                    for z in pedacos(*q):
                        soma += por(fila.pop(0), i, z)
        s = next((s for s in secoes if s.family == 0x5a693bbe and s.bucket == 3), None)
        if (q := reunir(niveis, nivel, 'decalque', m)) and s and decalque is not None:
            soma += por(s, decalque, (q[0], q[1], q[2], q[4], q[3]))
        s = next((s for s in secoes if s.family == 0xfa9cc069), None)
        if s:
            q = reunir(niveis, nivel, 'vidro', m)
            soma += por(s, s.mat, (q[0], q[1], q[2], q[4], q[3]), sem_uv=True)
        # vidro das luzes: cada osso leva os números que o molde usa nele, porque é o que diz ao jogo qual luz acende
        p, n, uv, t, o = reunir(niveis, nivel, 'lente', m)
        resta = set(np.unique(o).tolist())
        for s in (s for s in secoes if s.family == 0x389206d1):
            tem = resta & set(np.unique(m.bones_of(s)).tolist())
            if not tem:
                continue
            resta -= tem
            u, k = np.unique(t[np.isin(o[t[:, 0]], list(tem))], return_inverse=True)
            canais = {c: np.zeros((len(u), s.w[c]), 'u1') for c in range(52) if s.w[c]}
            for b in tem:
                for c, v in f.comum(s, m.bone[b]).items():
                    canais[c][o[u] == b] = v
            soma += por(s, s.mat, (p[u], n[u], None, o[u], k.reshape(-1, 3)), canais, sem_uv=True)
        for s in secoes:        # as rodas de longe do molde são as do jogo
            if id(s) not in f.feitas and {m.bone[b] for b in np.unique(m.bones_of(s))} == {'wheel_lf', 'wheel_lr'}:
                f.copiar(s)
        conta.append((soma, sorted(m.bone[b] for b in resta)))
    # esqueleto: banco, luzes e punhos no lugar dos da Street Glide
    movidos = {}
    ossos = lugares['ossos']
    for nome in ('seat_f', 'seat_r', 'taillight_l', 'indicator_lr', 'indicator_rr', 'headlight_l', 'indicator_lf', 'indicator_rf'):
        movidos[nome] = f.mover_osso(nome, ossos[nome])
    f.mover_osso('plate_r', ossos['taillight_m'])
    from gta6 import GRIPS
    i = m.id['handlebars']
    R, onde = np.linalg.inv(m.inv(i)[:3, :3]), m.world(i)
    achou = 0
    for lado in 'lr':
        fora, dentro = GRIPS['hbgrip_' + lado]
        forma = {q: o for o, _, q in m.shapes() if q in (fora, dentro)}
        # a forma mais longe do meio é o próprio punho; a outra guarda a distância que tinha dela
        lugar = {q: np.array(struct.unpack_from('<3f', m.raw, o + 16)) @ R + onde for q, o in forma.items()}
        punho = max(lugar, key=lambda q: abs(lugar[q][0]))
        d = np.array(lugares['punhos'][lado]) - lugar[punho]
        for q, o in forma.items():
            struct.pack_into('<3f', f.v, o + 16, *((lugar[q] + d - onde) @ np.linalg.inv(R)))
            achou += 1
    if achou != 4:
        raise SystemExit('não achei as quatro formas dos punhos')
    return f.fechar(), f.caixa, movidos, conta


def nomear(d, velho, novo):
    """O nome da moto por dentro do modelo."""
    v = struct.unpack_from('<I', d, 8)[0] & ~15
    dados = d[16:16 + v]
    for fim in (b'\0', b'.#ft\0'):
        a, b = velho.encode() + fim, novo.encode() + fim
        dados, n = re.subn(rb'(?<![a-z0-9_])' + re.escape(a), b.ljust(len(a), b'\0'), dados)
        if not n:
            raise SystemExit('não achei o nome %s dentro do modelo' % velho)
    return d[:16] + dados + d[16 + v:]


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
    b, g, i = no_indice(p, velho) or sys.exit('o índice do handlinginfo não tem a moto do molde')
    d = p.blocks[b][1]
    if len(d) % GRUPO or (n := len(d) // GRUPO) & (n - 1):
        raise SystemExit('o índice do handlinginfo tem outro formato')
    linha = bytearray(d[g * GRUPO + 16 + 32 * i:g * GRUPO + 48 + 32 * i])
    struct.pack_into('<I', linha, 0, novo)
    d[g * GRUPO + i] = 0x80     # linha vaga
    d[g * GRUPO + 16 + 32 * i:g * GRUPO + 48 + 32 * i] = bytes(32)
    g = (novo >> 7) & (n - 1)
    i = next((i for i in range(16) if d[g * GRUPO + i] == 0x80), None)
    if i is None:
        raise SystemExit('o índice do handlinginfo está cheio')
    d[g * GRUPO + i] = novo & 127
    d[g * GRUPO + 16 + 32 * i:g * GRUPO + 48 + 32 * i] = linha


def fichas(z, moto, c):
    """As fichas do molde com nomes próprios, sem a sirene, e todas as versões de fábrica iguais à escolhida (preta)."""
    import game
    from hashes import joaat, name64
    from pso import Pso
    j = json.loads(z.read('pack.json'))
    velho, novo, base = j['name'], moto['nome'], j['base']
    reg = {k: Pso(z.read('bike/%s.zmt' % k)) for k in game.RECS}
    info = reg['vehicleinfo']
    jogo = game.Game(c['jogo'], c['vicerpf'], gta.LOCAL / 'cache')
    original = Pso(jogo.records(base)['vehicleinfo'])
    ordem = [original.name(*x) for x in original.objects() if original.blocks[x[0]][0] == VERSAO]
    versoes = [x for x in info.objects() if info.blocks[x[0]][0] == VERSAO]

    def lista(b, o):
        n, tb, to = info.target(info.blocks[b][1], o + 32, 0x5c)
        return [info.get(tb, to + 4 * i, 4) for i in range(n)], info.blocks[tb][0]
    espaco = {}
    for r in (info, Pso(jogo.table('common')), Pso(jogo.table('merged'))):
        for b, o in r.objects():
            if r.blocks[b][0] == PECA:
                espaco.setdefault(r.name(b, o), r.get(b, o + [h for h, _ in r.hashes(PECA)][1], 4))
    itens, tipo = lista(*versoes[ordem.index(int(moto['versao_de_fabrica'], 16))])
    fora = {int(x, 16) for x in moto['sem_sirene']}
    antes = len(itens)
    itens = [x for x in itens if espaco.get(x) not in fora]
    if antes - len(itens) != len(fora):
        raise SystemExit('a sirene do molde não está como esperado')
    nomes = {p.name(b, o) for p in reg.values() for b, o in p.objects()} - {0}
    n64 = name64(velho), name64(novo)
    troca = {x: joaat('%s_%08x' % (novo, x)) for x in nomes}
    troca[joaat(velho)] = joaat(novo)
    troca[n64[0] & 0xffffffff] = n64[1] & 0xffffffff
    if len(set(troca.values())) != len(troca) or set(troca.values()) & set(espaco):
        raise SystemExit('dois registros ficaram com o mesmo nome')
    for b, o in versoes:
        q = info.alloc(tipo, struct.pack('<%dI' % len(itens), *itens), 16)
        struct.pack_into('<2IQ', info.blocks[b][1], o + 32, len(itens), len(itens), (q[0] + 1) | q[1] << 20)
    for p in reg.values():
        for b, o, w in {q for x in p.objects() for q in p.walk(p.blocks[x[0]][0], *x)}:
            v = p.get(b, o, w)
            if w == 8 and v == n64[0]:
                p.put(b, o, 8, n64[1])
            elif w == 4 and v in troca:
                p.put(b, o, 4, troca[v])
    renomear_no_indice(reg['handlinginfo'], joaat(velho), joaat(novo))
    # o nome por extenso na ficha do veículo: é por ele que o jogo procura o texto do nome da moto
    texto = [d for t, d, _ in info.blocks if t == 0x10 and d.count(velho.encode() + b'\0') == 1]
    if len(texto) != 1 or len(novo) > len(velho):
        raise SystemExit('não achei o nome do molde na ficha do veículo')
    i = texto[0].index(velho.encode() + b'\0')
    texto[0][i:i + len(velho)] = novo.encode().ljust(len(velho), b'\0')
    b, o = next(x for x in info.objects() if info.blocks[x[0]][0] == CARRO)
    info.put(b, o + SOM, 4, joaat(base))
    return reg, j, len(itens)


def main():
    sys.stdout.reconfigure(encoding='utf8')
    c, moto = gta.config(), json.loads((AQUI / 'moto.json').read_text('utf8'))
    if 'instalador' not in c:
        sys.exit('Ponha em local/config.json o "instalador": a pasta com o código do Bike Installer.')
    sys.path.insert(0, c['instalador'])
    from lists import loose
    fora = gta.LOCAL / 'motos' / moto['nome']
    niveis, lugares = np.load(fora / 'lisos.npz'), json.loads((fora / 'lugares.json').read_text())
    imagem = imagens(moto)
    z = zipfile.ZipFile(c['molde_vcpd'])
    reg, j, n = fichas(z, moto, c)
    corpo, numero = {}, 0
    f = zft.Molde(z.read('bike/%s_hi.zft' % j['name']))
    codigos = {i: f.codigo(i, 3) for i in f.livres()}
    for x, alvos in moto['niveis'].items():
        d, caixa, movidos, conta = modelo(z.read('bike/%s%s.zft' % (j['name'], x)), niveis, list(range(numero, numero + len(alvos))), imagem, lugares, codigos)
        numero += len(alvos)
        corpo[x] = nomear(d, j['name'] + x, moto['nome'] + x)
        print('%-5s %5.1f MB, triângulos e luzes sem vidro por nível: %s' % (x or 'longe', len(d) / 1e6, conta))
        if x == '_hi':
            caixa_hi, lampadas = caixa, movidos
    lamps = {k: [v[0], lampadas[k][1] if k in lampadas else v[1]] for k, v in j['lamps'].items()}
    pack = dict(format=1, name=moto['nome'], base=j['base'], title=moto['titulo'], credit={}, handling=j.get('handling') or {}, lamps=lamps, box=caixa_hi)
    leia = '%s: moto nova para o GTA VI. Nome para chamar: %s\nMalha convertida de um mod do GTA V feito por outra pessoa: só para uso próprio.\n' % (moto['titulo'], moto['nome'])
    arq = fora / (moto['nome'] + '.bikepack')
    with zipfile.ZipFile(arq, 'w', zipfile.ZIP_DEFLATED) as s:
        s.writestr('pack.json', json.dumps(pack, indent=1))
        s.writestr('README.txt', leia)
        for x, d in corpo.items():
            s.writestr('bike/%s%s.zft' % (moto['nome'], x), d)
        for k, p in reg.items():
            s.writestr('bike/%s.zmt' % k, loose(p.build()))
    print('%d peças de série; %s (%.1f MB)' % (n, arq, arq.stat().st_size / 1e6))


if __name__ == '__main__':
    main()