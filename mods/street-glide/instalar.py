"""Instala a moto na pasta de mods, com o jogo fechado, sem mexer nas outras motos.

  python mods/street-glide/instalar.py F:/Vodka/mods F:/Vodka/_backup_antes-street-glide

Guarda antes as tabelas que as motos dividem. Se algo falhar, elas voltam como estavam.
"""
import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parents[1] / 'ferramentas'))
import gta  # noqa: E402


def aberto():
    r = subprocess.run(['tasklist', '/fo', 'csv', '/nh'], capture_output=True, text=True, errors='replace', check=True).stdout.lower()
    return [n for n in ('vodka.exe', 'game_scarlett_master.exe') if '"%s"' % n in r]


def resumo(pasta, fora=()):
    return {str(f.relative_to(pasta)): hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(pasta.rglob('*')) if f.is_file() and f.relative_to(pasta).parts[0] not in fora}


def main():
    sys.stdout.reconfigure(encoding='utf8')
    ensaio = '--ensaio' in sys.argv
    mods, copia = (Path(a) for a in [a for a in sys.argv[1:] if a != '--ensaio'])
    if not ensaio and aberto():
        sys.exit('O jogo está aberto (%s). Feche e rode de novo; nada foi mudado.' % ', '.join(aberto()))
    c, moto = gta.config(), json.loads((AQUI / 'moto.json').read_text('utf8'))
    sys.path.insert(0, c['instalador'])
    from shelf import Shelf
    nome = moto['nome']
    novo, script = mods / 'carloader' / 'new', mods / 'scripts' / 'street-glide'
    if not (mods / 'carloader.dll').is_file() or not novo.is_dir():
        sys.exit('Esta pasta de mods não tem o carloader; nada foi mudado.')
    if copia.exists():
        sys.exit('A cópia %s já existe; escolha outro nome. Nada foi mudado.' % copia)
    copia.mkdir(parents=True)
    for f in novo.glob('*.zmt'):
        shutil.copy2(f, copia / f.name)
    for p, n in ((novo / nome, nome), (script, 'script')):
        if p.exists():
            shutil.copytree(p, copia / n)
    tabelas = {f.name for f in novo.glob('*.zmt')}
    outras = resumo(novo, tabelas | {nome})
    antes = {d.name for d in novo.iterdir() if d.is_dir()}
    pacote = gta.LOCAL / 'motos' / nome / (nome + '.bikepack')
    try:
        r = Shelf(dict(game=c['jogo'], vicerpf=c['vicerpf']), gta.LOCAL / 'cache').add(pacote, mods, None)
        script.mkdir(parents=True, exist_ok=True)
        for f in ('main.lua', 'manifest.ini'):
            shutil.copy2(AQUI / 'nome' / f, script / f)
        with zipfile.ZipFile(pacote) as z:
            for f in z.namelist():
                if f.startswith('bike/') and (novo / nome / f[5:]).read_bytes() != z.read(f):
                    raise RuntimeError('%s foi gravado diferente do pacote' % f)
        if resumo(novo, {f.name for f in novo.glob('*.zmt')} | {nome}) != outras or set(r['all']) != antes | {nome}:
            raise RuntimeError('outra moto mudou durante a instalação')
    except BaseException:
        for f in copia.glob('*.zmt'):
            shutil.copy2(f, novo / f.name)
        for p, n in ((novo / nome, nome), (script, 'script')):
            shutil.rmtree(p, ignore_errors=True)
            if (copia / n).exists():
                shutil.copytree(copia / n, p)
        print('Falhou; voltei tudo como estava.')
        raise
    print('Instalada: %s. Motos na pasta: %s. As outras não mudaram. Cópia das tabelas: %s' % (r['title'], ', '.join(r['all']), copia))


if __name__ == '__main__':
    main()
