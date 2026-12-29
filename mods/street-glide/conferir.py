"""Instala o pacote numa pasta de teste dentro de local/, como o instalador faria, e relê o que o jogo vai ler."""
import json
import shutil
import struct
import sys
import zipfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parents[1] / 'ferramentas'))
import gta  # noqa: E402
import numpy as np  # noqa: E402
import zft  # noqa: E402


def main():
    sys.stdout.reconfigure(encoding='utf8')
    c, moto = gta.config(), json.loads((AQUI / 'moto.json').read_text('utf8'))
    sys.path.insert(0, c['instalador'])
    from gta6 import GRIPS, Shell
    from hashes import joaat, name64
    from pso import Pso
    from shelf import Shelf
    nome, fora = moto['nome'], gta.LOCAL / 'motos' / moto['nome']
    erros = []

    def ver(ok, texto):
        print('  %s %s' % ('ok  ' if ok else 'ERRO', texto))
        if not ok:
            erros.append(texto)
    teste = fora / 'teste' / 'mods'
    if teste.parent.exists():
        shutil.rmtree(teste.parent)
    teste.mkdir(parents=True)
    (teste / 'carloader.dll').write_bytes(b'teste')
    r = Shelf(dict(game=c['jogo'], vicerpf=c['vicerpf']), gta.LOCAL / 'cache').add(fora / (nome + '.bikepack'), teste, None)
    ver(r['all'] == [nome], 'o instalador aceita o pacote e grava as tabelas')
    pasta = Path(r['folder'])
    niveis = np.load(fora / 'lisos.npz')
    lugares = json.loads((fora / 'lugares.json').read_text())
    from montar import imagens
    originais = imagens(moto)
    numero, codigos = 0, {}
    for x, alvos in moto['niveis'].items():
        raw = (pasta / (nome + x + '.zft')).read_bytes()
        v, g = (k & ~15 for k in struct.unpack_from('<2I', raw, 8))
        m = Shell(raw)
        quem = nome + (x or ' (longe)')
        ver(len(raw) == 16 + v + g and v % 0x10000 == 0 and g % 0x10000 == 0 and m.nv == v, quem + ': tamanho e cabeçalho')
        ver(b'vcpdbike' not in raw, quem + ': sem o nome do molde')
        for l in range(len(alvos)):
            pior = raio = 0
            contas = reto = True
            pontos, ossos = [], set()
            for s in m.levels[l]:
                p, t = m.points_of(s), m.tris_of(s)
                reto &= not any(s.w[k] and s.off[k] % 4 for k in range(52))
                if np.ptp(p, axis=0).max() < .001:
                    continue
                n = zft.ler_normais(m.raw_channel(s, 4).copy().view('<u4')[:, 0])
                f = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
                pior = max(pior, ((f * n[t].sum(1)).sum(1) < 0).mean())
                pontos.append(p[t].reshape(-1, 3))
                b = m.bones_of(s)
                ossos |= {m.bone[k] for k in np.unique(b)}
                # cada grupo tem de caber na esfera que o jogo usa para decidir se ele aparece
                ib = m.p(m.p(s.geo + 64))
                a = struct.unpack_from('<Q', m.raw, ib + 24)[0] - 0x60000000
                k, nt = struct.unpack_from('<H', m.G, a)[0], struct.unpack_from('<I', m.G, a + 4)[0]
                h = np.frombuffer(m.G, '<u2', 8 * k, a + 12).reshape(k, 8)
                contas &= struct.unpack_from('<2HI', m.raw, m.p(s.geo + 64) + 8) == (k, nt, struct.unpack_from('<I', m.G, a + 8)[0] << 8 | 0x80)
                dono = np.frombuffer(m.G, '<u4', nt, a + 12 + 16 * k) >> 21
                xy = h[:, 4].astype(int) | h[:, 5].astype(int) << 16
                centro = (np.stack([xy & 4095, xy >> 12 & 4095, (h[:, 6] & 4095).astype(int)], 1) - 2048) / 16
                d = np.linalg.norm(p[t] - centro[dono][:, None], axis=2).max(1) - h[:, 1].copy().view('<f2')[dono]
                raio = max(raio, d.max())
            q = np.concatenate(pontos)
            certo = np.concatenate([niveis[k][niveis[k[:-1] + 't']].reshape(-1, 3) for k in niveis.files if k.startswith('%d|' % numero) and k.endswith('|p')])
            ver(abs(len(q) - len(certo)) <= .02 * len(certo) + 3000, '%s nível %d: %d triângulos (a malha tem %d)' % (quem, l, len(q) // 3, len(certo) // 3))
            if x:
                a, b = (np.unique(np.round(k, 3), axis=0) for k in (q, certo))
                ver(abs(a.min(0) - b.min(0)).max() < .002 and abs(a.max(0) - b.max(0)).max() < .002, '%s nível %d: mesma forma e lugar' % (quem, l))
            ver(not any(s.family in (0x4aa38282, 0x476ac73a) and not {m.bone[k] for k in np.unique(m.bones_of(s))} <= {'wheel_lf', 'wheel_lr'} and np.ptp(m.points_of(s), axis=0).max() > .001 for s in m.levels[l]), '%s nível %d: nada depende das tintas do jogo' % (quem, l))
            ver(pior < .05, '%s nível %d: faces viradas para fora (pior parte %.1f%% ao contrário)' % (quem, l, 100 * pior))
            ver(contas, '%s nível %d: as duas contagens de triângulos iguais' % (quem, l))
            ver(reto, '%s nível %d: canais de vértice em múltiplos de 4 bytes' % (quem, l))
            ver(raio <= 0, '%s nível %d: grupos dentro das esferas' % (quem, l))
            ver(not any('siren' in o for o in ossos), '%s nível %d: nada nas luzes de sirene' % (quem, l))
            numero += 1
        ver(np.abs(m.world(m.id['seat_f']) - lugares['ossos']['seat_f']).max() < 1e-3 and np.abs(m.world(m.id['headlight_l']) - lugares['ossos']['headlight_l']).max() < 1e-3, quem + ': banco e farol no lugar')
        f = zft.Molde(raw)
        for k, o in f.fichas.items():
            codigos.setdefault(f.codigo(*k), set()).add(f.imagem(*k).tobytes())
        cores = [f.imagem(*k) for k in f.fichas if k[1] == 0]
        ver(all(any(zft.reduzir(i, c.shape[1], c.shape[0]).shape == c.shape and c.shape[0] >= 128 and np.abs(c[:, :, :3] - zft.reduzir(i, c.shape[1], c.shape[0])[:, :, :3]).mean() < 6 for c in cores) for a, i in originais.items() if x or a not in ('decalque', 'tela')), quem + ': texturas da moto na ordem do jogo')
        formas = {h: o for o, _, h in m.shapes()}
        i = m.id['handlebars']
        e = 0
        for lado in 'lr':
            mundo = [np.array(struct.unpack_from('<3f', m.raw, formas[h] + 16)) @ np.linalg.inv(m.inv(i)[:3, :3]) + m.world(i) for h in GRIPS['hbgrip_' + lado]]
            e = max(e, min(np.abs(p - lugares['punhos'][lado]).max() for p in mundo))
        ver(e < 1e-3, quem + ': mãos nos punhos')
    ver(all(len(v) == 1 for v in codigos.values()), 'cada código de textura tem uma imagem só, nos três arquivos')
    info = Pso((pasta / 'vehicleinfo.zmt').read_bytes())
    tem = {info.name(*x) for x in info.objects()}
    ver(joaat('vcpdbike') not in tem and any(True for _ in tem), 'fichas com nomes próprios')
    from montar import no_indice
    pilotagem = Pso((pasta / 'handlinginfo.zmt').read_bytes())
    ver(no_indice(pilotagem, joaat(nome)) and not no_indice(pilotagem, joaat('vcpdbike')), 'índice da pilotagem com o nome novo no lugar certo')
    resto = [k.name for k in pasta.glob('*.zmt') for _, d, _ in Pso(k.read_bytes()).blocks if any(h in bytes(d) for h in (struct.pack('<I', joaat('vcpdbike')), struct.pack('<Q', name64('vcpdbike')), b'vcpdbike'))]
    ver(not resto, 'nenhuma ficha guarda o nome do molde %s' % (resto or ''))
    pecas = {}
    for b, o in info.objects():
        if info.blocks[b][0] == 0x51019114:
            n, tb, to = info.target(info.blocks[b][1], o + 32, 0x5c)
            pecas[tuple(info.get(tb, to + 4 * i, 4) for i in range(n))] = 1
    ver(len(pecas) == 1, 'todas as versões de fábrica iguais')
    quais = set(next(iter(pecas)))
    from game import Game
    jogo = Game(c['jogo'], c['vicerpf'], gta.LOCAL / 'cache')
    lista, achadas = {}, set()
    for p in (info, Pso(jogo.table('common')), Pso(jogo.table('merged'))):      # as tintas ficam na tabela comum do jogo
        for b, o in p.objects():
            if p.blocks[b][0] == 0x0caef606 and p.name(b, o) in quais:
                achadas.add(p.name(b, o))
                lista.setdefault(p.get(b, o + [h for h, _ in p.hashes(0x0caef606)][1], 4), p.name(b, o))
    ver((lista.get(0xfdb508cb), lista.get(0x96853611)) == (0xcd483452, 0x7d72166d), 'tinta de fábrica preta nas fichas')
    # um item sem registro só é aceito se o jogo já o tem assim na Sovereign
    velho = Pso(jogo.records('sovereign107')['vehicleinfo'])
    dela = set()
    for b, o in velho.objects():
        if velho.blocks[b][0] == 0x51019114:
            n, tb, to = velho.target(velho.blocks[b][1], o + 32, 0x5c)
            dela |= {velho.get(tb, to + 4 * i, 4) for i in range(n)}
    ver(quais - achadas <= dela, 'todas as peças da lista existem (%d que o próprio jogo também deixa sem registro)' % len(quais - achadas))
    ver(not {0xf7df3bd4, 0x2964c66a, 0x6bb95519} & set(lista), 'sem sirene na lista de peças')
    shutil.rmtree(teste.parent)
    print('Pacote: %s' % ('com %d erro(s)' % len(erros) if erros else 'ok'))
    return 1 if erros else 0


if __name__ == '__main__':
    sys.exit(main())