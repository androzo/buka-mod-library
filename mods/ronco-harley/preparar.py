"""Prepara o que o mod leva dentro, a partir do pacote de som do GTA V e da tabela de som do GTA VI.

  python mods/ronco-harley/preparar.py "caminho/do/pacote.rar"

Tudo vai para local/ronco-harley, fora do Git: o som é de outro autor e os números saem do jogo.
  banco/ronco.wav, ronco.txt   aceleração, desaceleração e marcha lenta, e uma linha para cada volta do motor
  banco/partida.wav, pops.wav  o arranque com o motor pegando, e quatro estouros do escapamento

O pacote não tem motor de arranque: ele vem da gravação de uma Road King (CC0) que está no V-Twin Cruiser, do kit ModDev.
  gerado/som_reserva.h         o som que o jogo dá a uma moto sem ficha própria, e o que passa a ficar no lugar
"""
import json
import struct
import subprocess
import sys
import wave
import zlib
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / 'tools'), str(RAIZ / 'local' / 'pylib')]
import gta  # noqa: E402
import numpy as np  # noqa: E402

FORA = gta.LOCAL / 'ronco-harley'
SETE = Path('C:/Program Files/7-Zip/7z.exe')
TABELA = 'audio.rpf/224809cfb0444ed7.rpf/1f59393d72ae05bb'
TAXA, ORIGEM = 48000, 32000

# nomes dos sons no pacote (29 bits do hash)
ESCAPE_SOBE, ESCAPE_DESCE, ESCAPE_LENTA = 0x03AB9171, 0x0E804842, 0x179DDCAA
MOTOR_SOBE, MOTOR_DESCE = 0x1F7402AA, 0x18648298
PEGADA = 0x10ADAA99
ARRANQUE = RAIZ.parent / 'ModDev/vtwin-cruiser/audio/roadking/partida.wav'
ESTOUROS = (0x08D3F9BA, 0x0E83C51B, 0x1706D620, 0x1CAC216C)

# volume do motor sobre o do escapamento, e o da marcha lenta, que no GTA V é abaixado pelo jogo
MOTOR, LENTA = .55, .42


def arquivos_rpf7(d):
    """Os arquivos de um .rpf aberto do GTA V."""
    magica, n, _, cifra = struct.unpack_from('<4I', d)
    if magica != 0x52504637 or cifra not in (0, 0x4E45504F):
        sys.exit('o .rpf não é do GTA V ou está cifrado')
    r = {}
    for i in range(n):
        q, tam = struct.unpack_from('<QI', d, 16 + i * 16)
        if struct.unpack_from('<I', d, 20 + i * 16)[0] == 0x7FFFFF00 or q >> 63:
            continue
        a = 16 + n * 16 + (q & 0xffff)
        nome = d[a:d.index(b'\0', a)].decode()
        junto, onde = q >> 16 & 0xffffff, (q >> 40) * 512
        r[nome] = zlib.decompress(d[onde:onde + junto], -15) if junto else d[onde:onde + tam]
    return r


def sons_awc(d):
    """{nome: (amostras, [(amostra, Hz) de cada volta])} de um .awc com sons sem compressão."""
    if d[:4] != b'ADAT':
        sys.exit('o .awc está cifrado ou é de outro tipo')
    marcas, n = struct.unpack_from('<HI', d, 6)
    p = 16 + (2 * n if marcas & 1 else 0)
    nomes = struct.unpack_from('<%dI' % n, d, p)
    p += 4 * n
    r = {}
    for x in nomes:
        partes = {}
        for _ in range(x >> 29):
            q, = struct.unpack_from('<Q', d, p)
            p += 8
            partes[q >> 56] = d[q & 0xfffffff:(q & 0xfffffff) + (q >> 28 & 0xfffffff)]
        amostras, _, taxa = struct.unpack_from('<IiH', partes[0xfa])
        if partes[0xfa][-1] or abs(taxa - ORIGEM) > 10:
            sys.exit('som em formato não esperado')
        som = np.frombuffer(partes[0x55], '<i2')[:amostras].astype(float) / 32768
        v = partes.get(0x5a, b'')
        r[x & 0x1fffffff] = som, [struct.unpack_from('<If', v, k) for k in range(0, len(v) - 11, 12)]
    return r


def para_48k(x):
    """32 kHz para 48 kHz, pelo espectro."""
    folga = 1600
    x = np.concatenate([np.zeros(folga), x, np.zeros(folga + -(len(x)) % 2)])
    f = np.fft.rfft(x)
    m = len(x) * 3 // 2
    return np.fft.irfft(np.concatenate([f, np.zeros(m // 2 + 1 - len(f))]), m)[folga * 3 // 2:-folga * 3 // 2] * 1.5


def atraso(a, b):
    """Quantas amostras b tem que andar para cair em cima de a, e se está de cabeça para baixo."""
    n = 1 << 20
    c = np.fft.irfft(np.fft.rfft(a, n) * np.conj(np.fft.rfft(b, n)), n)
    c[2000:-2000] = 0
    i = int(np.argmax(abs(c)))
    return (i if i < n // 2 else i - n), np.sign(c[i])


def somar(escape, motor):
    """As duas gravações da mesma arrancada, uma do escapamento e outra do motor, sem uma apagar o grave da outra."""
    d, s = atraso(escape, motor)
    m = np.zeros(len(escape))
    a, b = max(0, d), min(len(escape), len(motor) + d)
    m[a:b] = motor[a - d:b - d]
    return escape + m * s * MOTOR, d, s


def graves(x):
    f = np.fft.rfft(x)
    hz = np.fft.rfftfreq(len(x), 1 / TAXA)
    f[(hz < 50) | (hz > 600)] = 0
    return np.fft.irfft(f, len(x))


def olhar(x, meio, volta, n=240):
    y = np.interp(meio + (np.arange(n) / n - .5) * volta, np.arange(len(x)), x)
    return y / (np.sqrt((y ** 2).sum()) + 1e-9)


def em_circulo(x, marcas):
    """A marcha lenta foi gravada para tocar em círculo. Cada volta sai do lugar em que está, sem procurar outra parecida: na
    ordem, elas refazem a gravação inteira, com a irregularidade do motor, e a última emenda na primeira."""
    n = round(len(x) / np.median([v for _, v in marcas]))
    v = len(x) / n
    volta = int(np.ceil(v)) + 2
    return np.concatenate([x[-volta:], x, x[:volta]]), [(volta + i * v, v) for i in range(n)]


def gravar(nome, x):
    f = FORA / 'banco' / nome
    f.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(f), 'wb') as w:
        w.setparams((1, 2, TAXA, 0, 'NONE', ''))
        w.writeframes((np.clip(x, -1, 1) * 32767).astype('<i2').tobytes())
    print('%s: %.1f s' % (nome, len(x) / TAXA))


def partida(pegada):
    """0,6 s do motor de arranque e o instante em que o motor pega, da Road King, e daí em diante o motor do pacote. O motor do
    pacote entra em 0,82 s: é o CRANK de ronco.h, até onde a partida toca mesmo com a moto andando."""
    with wave.open(str(ARRANQUE), 'rb') as w:
        if w.getparams()[:3] != (1, 2, TAXA):
            sys.exit('a gravação do arranque não está no formato esperado')
        r = np.frombuffer(w.readframes(w.getnframes()), '<i2') / 32768
    q = lambda s: int(s * TAXA)
    a = r[q(1.08):q(1.90)].copy()
    pega = q(1.69) - q(1.08)            # aqui o motor pega: o arranque, gravado baixo, sobe mais
    a *= np.interp(np.arange(len(a)), [0, pega - 480, pega], [4.5, 4.5, 2.4])
    a[:480] *= np.linspace(0, 1, 480)
    junta = q(.10)
    a[-junta:] *= np.linspace(1, 0, junta) ** .5
    x = np.zeros(len(a) - junta + q(1.4))
    x[:len(a)] = a
    p = pegada[:q(1.4)] / abs(pegada).max() * .8
    p[:junta] *= np.linspace(0, 1, junta) ** .5
    x[len(a) - junta:] += p
    return np.clip(x, -.95, .95)


def banco(sons):
    k = TAXA / ORIGEM
    trechos = []        # som, voltas (meio, tamanho), tipo: 0 puxando, 1 soltando, 2 marcha lenta
    for tipo, a, b in ((0, ESCAPE_SOBE, MOTOR_SOBE), (1, ESCAPE_DESCE, MOTOR_DESCE)):
        x, d, s = somar(para_48k(sons[a][0]), para_48k(sons[b][0]))
        print('%s: motor %+d amostras, %s' % (('subindo', 'descendo')[tipo], d, 'invertido' if s < 0 else 'igual'))
        trechos.append((x, [(m * k, TAXA / hz) for m, hz in sons[a][1]], tipo))
    x = para_48k(sons[ESCAPE_LENTA][0]) * LENTA
    trechos.append((*em_circulo(x, [(m * k, TAXA / hz) for m, hz in sons[ESCAPE_LENTA][1]]), 2))

    # cada gravação conta a volta a partir de um ponto diferente do motor: acerta pela primeira
    molde = np.mean([olhar(graves(trechos[0][0]), m, v) for m, v in trechos[0][1][4:40]], 0)
    tudo, linhas, inicio = [], [], 0
    for x, voltas, tipo in trechos:
        g = graves(x)
        lentas = sorted(voltas, key=lambda q: -q[1])[2:38]
        notas = [(np.mean([olhar(g, m + f / 120 * v, v) @ molde for m, v in lentas]), f / 120) for f in range(-60, 60)]
        nota, f = max(notas) if tipo < 2 else (0, 0)
        print('tipo %d: %d voltas, %.0f a %.0f rpm, começo da volta %+.2f, semelhança %.2f' % (
            tipo, len(voltas), 120 * TAXA / max(v for _, v in voltas), 120 * TAXA / min(v for _, v in voltas), f, nota))
        forca = [np.sqrt((x[int(max(0, m - v)):int(m + v)] ** 2).mean()) for m, v in voltas]
        for i, (m, v) in enumerate(voltas):
            m += f * v
            if m - v < 0 or m + v >= len(x):
                continue
            perto = np.mean([forca[j] for j in range(len(voltas)) if abs(np.log(voltas[j][1] / v)) < .08]) if tipo < 2 else forca[i]
            linhas.append('%d %d %d %.3f' % (inicio + m, v, tipo, np.clip(np.sqrt(perto / forca[i]), .6, 1.7)))
        tudo.append(x)
        inicio += len(x)
    som = np.concatenate(tudo)
    alto = abs(som).max()
    gravar('ronco.wav', som / alto * .97)
    (FORA / 'banco' / 'ronco.txt').write_text('\n'.join(linhas) + '\n', 'ascii')

    gravar('partida.wav', partida(para_48k(sons[PEGADA][0])))
    cada = max(len(para_48k(sons[e][0])) for e in ESTOUROS) + 200
    pops = []
    for e in ESTOUROS:
        x = para_48k(sons[e][0])
        x[-700:] *= np.linspace(1, 0, 700) ** 2
        x[:24] *= np.linspace(0, 1, 24)
        pops.append(np.pad(x / abs(x).max() * .8, (0, cada - len(x))))
    gravar('pops.wav', np.concatenate(pops))


def som_reserva(c):
    """O conjunto de sons que o jogo dá a uma moto sem ficha própria (5DEAA6B8), e o da Sovereign sem o motor."""
    r = subprocess.run([c['vicerpf'], '--names', str(c['names']), 'cat', (c['game'] / TABELA).as_posix()], capture_output=True)
    if r.returncode:
        sys.exit(r.stderr.decode('utf8', 'replace'))
    d = r.stdout[8:]
    u = lambda o: struct.unpack_from('<I', d, o)[0]
    n = struct.unpack_from('<I', r.stdout, 0xD476F0)[0]
    onde = dict(struct.unpack_from('<2I', r.stdout, 0xD476F4 + 8 * i) for i in range(n))
    ref = lambda i: struct.unpack_from('<I', r.stdout, 0x1073670 + 8 * i)[0]
    MOTO, SOV, NADA, ENGINE = 0x5DEAA6B8, 0x0AAA8B43, 0x04D1D670, 0x1324C9DA
    conj = {}
    for x in (MOTO, SOV):
        f = onde[x]
        if (u(f), u(f + 8)) != (9, x):
            sys.exit('a tabela de som não é a da versão 1.0.2.1')
        s = onde[ref(u(f + 12))]
        if (u(s), u(s + 4)) != (168, 53):
            sys.exit('o conjunto de sons não tem 53 partes')
        conj[x] = f, s, struct.unpack_from('<106I', d, s + 8)
    f, s, era = conj[MOTO]
    _, _, sov = conj[SOV]
    if era[0::2] != sov[0::2]:
        sys.exit('os dois conjuntos não têm as mesmas partes na mesma ordem')
    vazio = next(i for i in range(0x20000) if ref(i) == NADA)
    fica = [vazio if nome == ENGINE else v for nome, v in zip(sov[0::2], sov[1::2])]
    v = onde[NADA]
    lista = lambda x: ', '.join('0x%Xu' % i for i in x)
    (FORA / 'gerado').mkdir(parents=True, exist_ok=True)
    (FORA / 'gerado' / 'som_reserva.h').write_text('''// Gerado por preparar.py a partir da tabela de som do jogo (versão 1.0.2.1). Posições contadas do começo dos dados.
#pragma once
#include <cstdint>
namespace mute {
const uint32_t CARD = 0x%X, SET = 0x%X, EMPTY = 0x%X;
const uint32_t CARD_IS[] = {%s};   // a moto sem ficha própria
const uint32_t SET_IS[] = {%s};
const uint32_t EMPTY_IS[] = {%s};
const int PARTS = 53, ENGINE_PART = %d;
const uint32_t NAMES[PARTS] = {%s};
const uint32_t WAS[PARTS] = {%s};
const uint32_t WANT[PARTS] = {%s};
}
''' % (f, s, v, lista(struct.unpack_from('<4I', d, f)), lista((u(s), u(s + 4))), lista(struct.unpack_from('<5I', d, v)),
       era[0::2].index(ENGINE), lista(era[0::2]), lista(era[1::2]), lista(fica)), 'utf8')
    print('som reserva: %d das 53 partes mudam' % sum(a != b for a, b in zip(era[1::2], fica)))


def main():
    pacote = Path(sys.argv[1])
    solto = FORA / 'pacote'
    r = subprocess.run([str(SETE), 'x', '-y', '-o' + str(solto), str(pacote)], capture_output=True)
    if r.returncode:
        sys.exit('o 7-Zip não abriu o pacote')
    dentro = arquivos_rpf7(next(solto.rglob('dlc.rpf')).read_bytes())
    banco(sons_awc(dentro['harleysound.awc']))
    som_reserva(gta.config())


if __name__ == '__main__':
    main()
