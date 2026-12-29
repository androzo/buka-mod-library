"""Bike Installer: adds a ready-made bike (.bikepack) to GTA VI next to the bikes that are already there, or takes one out.
Copyright (C) 2026. Free software under the GNU GPL v3 (see LICENSE.txt); file layouts learned from LCK Car Maker / Vehicle Forge and OpenSix (GPL-3.0)."""
import sys, os, json, re, subprocess, threading, traceback
from pathlib import Path
FROZEN = getattr(sys, 'frozen', False)
if not FROZEN:
    import site; sys.path.append(site.getusersitepackages()); sys.path.insert(0, str(Path(__file__).resolve().parent))
from shelf import Shelf, Problem, mods_folder
HERE = Path(sys.executable if FROZEN else __file__).resolve().parent; DATA = Path(os.environ.get('BIKE_INSTALLER_DATA') or HERE / 'installer data')


def running():
    """The game or a runner that is open now. The bike files must not change under it."""
    try: t = subprocess.run(['tasklist', '/FO', 'CSV', '/NH'], capture_output=True, text=True, errors='replace', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), timeout=20).stdout
    except Exception: return None
    return next((n for n in re.findall(r'^"([^"]+)"', t, re.M) if re.match(r'(?i)(gta ?6|gta ?vi|gtavi|larp|vodka)', n) and 'install' not in n.lower()), None)
def guess(c):
    """Fills in what can be found without asking."""
    for k, f in (('vicerpf', 'vicerpf.exe'), ('loader', 'carloader.dll')):
        if not Path(c.get(k) or '-').is_file(): c[k] = next((str(p) for p in [HERE / f, *sorted(HERE.glob('*/' + f))] if p.is_file()), '')
    if not c.get('mods'):
        p = Path(os.environ.get('LOCALAPPDATA', '-')) / 'larp-more-better'; c['mods'] = str(p) if mods_folder(p) else ''
    return c
def check(c):
    if not (Path(c['game'] or '-') / 'data.rpf').is_file(): return 'Choose your game folder, the one with data.rpf in it.'
    if not Path(c['vicerpf'] or '-').is_file(): return 'Choose vicerpf.exe.'
    m = mods_folder(c['mods']) if c['mods'] else None
    if m is None: return 'Choose the mods folder of Vodka, or your larp-more-better folder.'
    if not (m / 'carloader.dll').is_file() and not Path(c['loader'] or '-').is_file(): return 'Choose your copy of carloader.dll. Your mods folder has none yet.'


def window():
    import tkinter as tk; from tkinter import ttk, filedialog, messagebox
    try: import ctypes; ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception: pass
    try: conf = json.loads((DATA / 'config.json').read_text('utf8'))
    except Exception: conf = {}
    conf = guess({k: str(conf.get(k) or '') for k in ('game', 'vicerpf', 'mods', 'loader')}); w = tk.Tk(); w.title('Bike Installer'); w.resizable(False, False); f = ttk.Frame(w, padding=20); f.grid(); V = {}; busy = [False]
    packs = sorted(HERE.glob('*.bikepack')); V['pack'] = tk.StringVar(value=str(packs[0]) if packs else '')
    def folder(k): p = filedialog.askdirectory(parent=w); p and V[k].set(os.path.normpath(p))
    def file(k, name, pat): p = filedialog.askopenfilename(parent=w, filetypes=[(name, pat)]); p and V[k].set(os.path.normpath(p))
    rows = [('pack', 'Bike (.bikepack)', lambda: file('pack', 'Bike', '*.bikepack')), ('game', 'Game folder (the one with data.rpf in it)', lambda: folder('game')), ('mods', 'Mods folder of Vodka, or your larp-more-better folder', lambda: folder('mods')),
            ('vicerpf', 'vicerpf.exe', lambda: file('vicerpf', 'vicerpf.exe', 'vicerpf.exe')), ('loader', 'carloader.dll from Czft (only needed if your mods folder has none)', lambda: file('loader', 'carloader.dll', 'carloader.dll'))]
    for i, (k, label, pick) in enumerate(rows):
        V.setdefault(k, tk.StringVar(value=conf.get(k, ''))); ttk.Label(f, text=label).grid(row=i * 2, column=0, columnspan=2, sticky='w', pady=(0 if not i else 10, 3)); ttk.Entry(f, textvariable=V[k], width=70).grid(row=i * 2 + 1, column=0, sticky='we'); ttk.Button(f, text='Choose', command=pick).grid(row=i * 2 + 1, column=1, padx=(8, 0))
    say = tk.StringVar(value='Close the game, then press Install.'); ttk.Label(f, textvariable=say, wraplength=620, justify='left').grid(row=20, column=0, columnspan=2, sticky='w', pady=(18, 10)); b = ttk.Frame(f); b.grid(row=21, column=0, columnspan=2, sticky='we'); b.columnconfigure(0, weight=1); names = ttk.Combobox(b, state='readonly', width=28)
    def job(text, work):
        """Runs the slow part beside the window, so it stays alive."""
        c = {k: v.get().strip() for k, v in V.items()}; bad = check(c); g = None if bad else running()
        if bad or g or busy[0]: say.set(bad or ('Close the game first (%s is running).' % g if g else say.get())); return
        busy[0] = True; say.set(text); box = []; [x.state(['disabled']) for x in (go, out)]
        def run():
            try: DATA.mkdir(parents=True, exist_ok=True); (DATA / 'config.json').write_text(json.dumps({k: c[k] for k in ('game', 'vicerpf', 'mods', 'loader')}), 'utf8'); box.append(work(Shelf(c, DATA), c))
            except Problem as x: box.append(str(x))
            except PermissionError as x: box.append('Windows did not allow writing to %s. Move the installer to a normal folder, close the game and try again.' % (x.filename or 'a file'))
            except Exception as x: box.append('That did not work: %s. Nothing was changed. Details are in "installer data\\error.txt".' % x); DATA.is_dir() and (DATA / 'error.txt').write_text(traceback.format_exc(), 'utf8')
        def wait():
            if t.is_alive(): w.after(150, wait); return
            busy[0] = False; say.set(box[0]); [x.state(['!disabled']) for x in (go, out)]; fill()
        t = threading.Thread(target=run, daemon=True); t.start(); wait()
    def install():
        p = V['pack'].get().strip()
        if not Path(p or '-').is_file(): say.set('Choose the .bikepack file first.'); return
        def work(s, c): r = s.add(p, c['mods'], c['loader'] or None); return '%s is installed. Start the game and spawn: %s' % (r['title'], r['name'])
        job('Installing. The first time takes a little longer, because the game\'s vehicle lists are read.', work)
    def remove():
        n = names.get().split(' - ')[0]
        if n and messagebox.askokcancel('Remove', 'Remove %s from the game?' % names.get(), parent=w): job('Removing %s.' % n, lambda s, c: (s.remove(n, c['mods']), '%s is removed.' % n)[1])
    def fill(*_):
        """The bikes that are in the mods folder now."""
        try: m = mods_folder(V['mods'].get().strip()); l = ['%s - %s' % (c['name'], c['title']) for c in Shelf.listed(None, m / 'carloader' / 'new') if c['mine']]
        except Exception: l = []
        names.configure(values=l); names.set(names.get() if names.get() in l else l[0] if l else '')
    ttk.Label(b, text='Installed bikes').grid(row=0, column=0, sticky='e', padx=(0, 8)); names.grid(row=0, column=1); out = ttk.Button(b, text='Remove', command=remove); out.grid(row=0, column=2, padx=8); go = ttk.Button(b, text='Install', command=install); go.grid(row=0, column=3)
    V['mods'].trace_add('write', fill); fill(); return w, V, say, install, busy


if __name__ == '__main__':
    if len(sys.argv) == 7 and sys.argv[1] == '--add':      # without the window: --add <bikepack> <game> <vicerpf> <mods> <carloader.dll>
        try: r = Shelf(dict(game=sys.argv[3], vicerpf=sys.argv[4]), DATA).add(sys.argv[2], sys.argv[5], sys.argv[6]); t = json.dumps(r)
        except Exception as x: t = 'ERROR ' + str(x)
        DATA.mkdir(parents=True, exist_ok=True); (DATA / 'result.txt').write_text(t, 'utf8'); sys.exit(t.startswith('ERROR'))
    window()[0].mainloop()
