"""Modelagem de peças que já existem no GTA VI.

  python ferramentas/gta.py buscar "sovereign*"       procura peças no jogo
  python ferramentas/gta.py extrair <entrada> <peça>  tira a peça do jogo e cria pecas/<peça>/
  python ferramentas/gta.py medir <peça>              medidas, materiais e ossos
  python ferramentas/gta.py modelar <peça>            aplica pecas/<peça>/modelar.py
  python ferramentas/gta.py ver <peça>                página 3D com o antes e o depois
  python ferramentas/gta.py conferir <peça>           confere se a peça volta para o jogo

Nada aqui escreve na pasta do jogo nem na pasta de mods.
"""
import argparse
import base64
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
LOCAL = RAIZ / 'local'
sys.path.insert(0, str(Path(__file__).resolve().parent))
if importlib.util.find_spec('numpy') is None:
    sys.path.append(str(LOCAL / 'pylib'))
try:
    import numpy as np
except ImportError:
    sys.exit('Falta o numpy: python -m pip install -r requirements.txt')
from malha import Modelo  # noqa: E402
from zonas import zonas  # noqa: E402

NIVEIS = {'_hi': 'perto', '_mid': 'médio', '': 'longe'}


def config():
    f = LOCAL / 'config.json'
    if not f.is_file():
        sys.exit('Copie config.exemplo.json para local/config.json e ponha os caminhos deste PC.')
    c = json.loads(f.read_text('utf8'))
    c['jogo'] = Path(c['jogo'])
    c['nomes'] = RAIZ / c['nomes']
    for k in ('jogo', 'vicerpf'):
        if not Path(c[k]).exists():
            sys.exit('local/config.json: não encontrei %s' % c[k])
    return c


def vicerpf(c, *args):
    nomes = ['--names', str(c['nomes'])] if c['nomes'].is_file() else []
    r = subprocess.run([str(c['vicerpf']), *nomes, *map(str, args)], capture_output=True)
    return r.returncode, r.stdout.decode('utf8', 'replace').strip(), r.stderr.decode('utf8', 'replace').strip()


def pasta(peca):
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]*', peca):
        sys.exit('O nome da peça usa só letras minúsculas, números e hífen.')
    return RAIZ / 'pecas' / peca


def ficha(peca):
    f = pasta(peca) / 'peca.json'
    if not f.is_file():
        sys.exit('A peça %s ainda não existe. Use "extrair" primeiro.' % peca)
    return json.loads(f.read_text('utf8'))


def original(peca, entrada):
    return LOCAL / 'extraido' / peca / (entrada + '.glb')


def modelado(peca, entrada):
    return LOCAL / 'mods' / peca / (entrada + '.glb')


def troca_de_zonas(peca):
    """{código do jogo: código novo}: as zonas que a peça passa para outro acabamento."""
    return {int(a): b for a, b in ficha(peca).get('zonas', {}).items()}


def abrir_todos(peca, onde):
    r = {}
    for nivel, entrada in ficha(peca)['niveis'].items():
        f = onde(peca, entrada)
        if not f.is_file():
            sys.exit('Falta %s. Use "%s" primeiro.' % (f, 'extrair' if onde is original else 'modelar'))
        r[nivel] = Modelo.abrir(f)
    return r


def cmd_buscar(a):
    c = config()
    cod, out, err = vicerpf(c, 'find', c['jogo'], a.padrao)
    if cod:
        sys.exit(err or out)
    print(out or 'Nada encontrado. Sem a lista de nomes (local/nomes.txt), as peças só aparecem pelo código.')


def tirar(c, peca, entrada):
    destino = original(peca, entrada)
    destino.parent.mkdir(parents=True, exist_ok=True)
    # sem o nome na lista, o vicerpf dá ao arquivo o código da entrada; por isso o resultado é procurado e renomeado
    with tempfile.TemporaryDirectory(dir=LOCAL) as t:
        cod, out, err = vicerpf(c, 'convert', (c['jogo'] / entrada).as_posix(), '-o', t)
        glb = list(Path(t).rglob('*.glb'))
        if len(glb) != 1:
            return False, err or out
        glb[0].replace(destino)
    r = subprocess.run([str(c['vicerpf']), 'cat', (c['jogo'] / entrada).as_posix()], capture_output=True)
    if r.returncode or not r.stdout:
        return False, r.stderr.decode('utf8', 'replace')
    destino.with_suffix('').write_bytes(r.stdout)
    return True, out


def cmd_extrair(a):
    c = config()
    entrada = a.entrada.replace('\\', '/')
    m = re.fullmatch(r'(.+?)(_hi|_mid)?(\.z[a-z]+)', entrada)
    if not m:
        sys.exit('A entrada tem de ser um modelo, como levels.rpf/.../nome_hi.zft')
    base, _, ext = m.groups()
    f = pasta(a.peca) / 'peca.json'
    niveis = {}
    for sufixo, nivel in NIVEIS.items():
        e = base + sufixo + ext
        ok, msg = tirar(c, a.peca, e)
        if ok:
            niveis[nivel] = e
            print('%-6s %s' % (nivel, e))
        elif e == entrada:
            sys.exit('Não consegui extrair %s: %s' % (e, msg))
    f.parent.mkdir(parents=True, exist_ok=True)
    if f.is_file():
        print('peca.json já existia e ficou como estava.')
    else:
        f.write_text(json.dumps({'nome': a.peca, 'descricao': '', 'niveis': niveis}, ensure_ascii=False, indent=2) + '\n', 'utf8')
    py = f.parent / 'modelar.py'
    if not py.is_file():
        py.write_text('"""O que esta peça muda no modelo do jogo."""\nfrom malha import suave\n\n\n'
                      'def modelar(modelo, nivel):\n    modelo.deformar(lambda p: p)\n', 'utf8')
    print('Peça em pecas/%s. Edite o modelar.py.' % a.peca)


def cmd_medir(a):
    for nivel, m in abrir_todos(a.peca, original).items():
        lo, hi = m.caixa
        print('%s: %d vértices, %d triângulos, caixa %s a %s' % (
            nivel, sum(len(p.pontos) for p in m.partes), sum(len(p.triangulos) for p in m.partes), lo.round(3).tolist(), hi.round(3).tolist()))
        for p in m.partes:
            q = p.pontos
            print('   material %-2d %6d vértices  %s a %s' % (p.material, len(q), q.min(0).round(3).tolist(), q.max(0).round(3).tolist()))
        if nivel == 'perto' or len(ficha(a.peca)['niveis']) == 1:
            for n, w in m.ossos().items():
                print('   osso %-28s %s' % (n, w.round(3).tolist()))


def carregar(peca, funcao='modelar'):
    f = pasta(peca) / 'modelar.py'
    s = importlib.util.spec_from_file_location('modelar_' + peca.replace('-', '_'), f)
    mod = importlib.util.module_from_spec(s)
    s.loader.exec_module(mod)
    return getattr(mod, funcao)


def cmd_modelar(a):
    fazer = carregar(a.peca)
    niveis = ficha(a.peca)['niveis']
    for nivel, m in abrir_todos(a.peca, original).items():
        antes = [p.pontos for p in m.partes]
        fazer(m, nivel)
        d = np.concatenate([np.linalg.norm(p.pontos - q, axis=1) for p, q in zip(m.partes, antes)])
        f = modelado(a.peca, niveis[nivel])
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(m.bytes())
        print('%-6s %d de %d vértices movidos, no máximo %.1f cm' % (nivel, int((d > 1e-6).sum()), len(d), d.max() * 100))


def codigos(peca, entrada, partes):
    """Os códigos de acabamento de cada parte, lidos do arquivo original. None onde não dá para ler, como nas rodas."""
    f = original(peca, entrada).with_suffix('')
    if not f.is_file():
        return [None] * len(partes)
    z = zonas(f.read_bytes())
    r = [z[p.geometria] for p in partes]
    return [k if k is not None and len(k) == len(p.pontos) else None for k, p in zip(r, partes)]


def cmd_ver(a):
    b64 = lambda x: base64.b64encode(x.tobytes()).decode()
    fi = ficha(a.peca)
    acabamentos = {int(z): nome for nome, l in fi.get('acabamentos', {}).items() for z in l}
    grupos = [('antes', abrir_todos(a.peca, original))]
    if all(modelado(a.peca, e).is_file() for e in fi['niveis'].values()):
        grupos.append(('depois', abrir_todos(a.peca, modelado)))
    out, imagens = [], {}
    for quando, niveis in grupos:
        for nivel, m in niveis.items():
            for p, z in zip(m.partes, codigos(a.peca, fi['niveis'][nivel], m.partes)):
                T, P, N, UV = p.triangulos, p.pontos, p.normais, p.uv
                nome, img = m.imagem(p.material)
                if nome:
                    imagens[nome] = base64.b64encode(img).decode()
                nomes = np.full(len(T), 'Material %d' % p.material, object)
                if z is not None:
                    if quando == 'depois':
                        z = np.array([troca_de_zonas(a.peca).get(int(k), k) for k in z])
                    nomes = np.array([acabamentos.get(int(k), 'Zona %d' % k) for k in z[T[:, 0]]], object)
                for g in sorted(set(nomes)):
                    usados, t = np.unique(T[nomes == g], return_inverse=True)
                    out.append(dict(q=quando, l=nivel, m=g, t=nome, p=b64(P[usados].astype('<f4')), i=b64(t.astype('<u4')),
                                    n=b64((np.zeros_like(P) if N is None else N)[usados].astype('<f4')),
                                    u=b64((np.zeros((len(P), 2)) if UV is None else UV)[usados].astype('<f4'))))
    html = (Path(__file__).parent / 'visualizador.html').read_text('utf8')
    html = html.replace('/*DADOS*/[]', json.dumps(out)).replace('/*IMAGENS*/{}', json.dumps(imagens)).replace('{{NOME}}', a.peca)
    f = LOCAL / 'ver' / (a.peca + '.html')
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(html, 'utf8')
    print('%s (%.1f MB)' % (f, len(html) / 1e6))

def cmd_conferir(a):
    """Confere contra o modelo original e depois pede ao vicerpf para conferir o caminho de volta."""
    c = config()
    ruins = []
    feitos = abrir_todos(a.peca, modelado)
    for nivel, m in abrir_todos(a.peca, original).items():
        n = feitos[nivel]
        if [len(p.pontos) for p in m.partes] != [len(p.pontos) for p in n.partes]:
            ruins.append('%s: o número de vértices mudou' % nivel)
            continue
        for p, q in zip(m.partes, n.partes):
            T = p.triangulos
            if not np.array_equal(T, q.triangulos):
                ruins.append('%s, material %d: os triângulos mudaram' % (nivel, p.material))
                continue
            area = lambda P: np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1)
            sumiu = int(((area(p.pontos) > 1e-9) & (area(q.pontos) < 1e-12)).sum())
            if sumiu:
                print('aviso: %s, material %d: %d triângulos ficaram sem área' % (nivel, p.material, sumiu))
    if ruins:
        sys.exit('\n'.join(ruins))
    print('Malha: ok')
    cod, out, err = vicerpf(c, 'mod', 'check', c['jogo'], LOCAL / 'mods' / a.peca)
    print('\n'.join(x for x in (out, err) if x))
    if cod:
        sys.exit('vicerpf: a peça NÃO passou')
    print('vicerpf: a peça volta para o jogo')


def main():
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding='utf8')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    for nome, args in dict(buscar=['padrao'], extrair=['entrada', 'peca'], medir=['peca'], modelar=['peca'], ver=['peca'], conferir=['peca']).items():
        p = sub.add_parser(nome)
        for x in args:
            p.add_argument(x)
    a = ap.parse_args()
    globals()['cmd_' + a.cmd](a)


if __name__ == '__main__':
    main()
