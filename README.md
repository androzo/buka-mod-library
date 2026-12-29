# buka-mod-library

New bikes for GTA VI (story mode, offline, Xbox Series version 1.0.2.1), and the tools to remodel parts that already exist in the
game.

![Street Glide and Heritage together in the game](docs/images/both-bikes.webp)

| Harley Street Glide | Harley Davidson Heritage |
|---|---|
| ![Street Glide from behind, with a rider](docs/images/street-glide-riding.webp) | ![Heritage from the side](docs/images/heritage-side.webp) |
| ![Street Glide from the front](docs/images/street-glide-front.webp) | Spawn names: `stglide` and `heritage` |

The "HARLEY-DAVIDSON" and "107 MILWAUKEE-EIGHT" badges in the photos come from the separate Real Car Logos mod. Without it, the
Heritage shows the game's own badges.

## Install the Heritage

1. Download `harley-davidson-heritage-<version>.zip` from the [releases page](../../releases) and unzip it.
2. Close the game and double-click `install.bat`.
3. In the game, spawn `heritage` from your mod menu.

You need the game running in VODKA, with `carloader.dll` in its mods folder. **Nothing else: no Python, no Blender, no other bike mod.**
[Step by step and help](docs/INSTALL.md).

The installer builds the bike on your PC from your own copy of the game, in about a minute, because the game's files cannot be in a
download. It backs up what it is about to change and can take the bike out again.

## Mods

| Mod | What it is | Download | Status |
|---|---|---|---|
| [Harley Davidson Heritage](mods/harley-davidson-heritage/MOD.md) | New bike made from the game's Sovereign, black and chrome, with leather saddlebags, a tall handlebar and whitewall tires | [Yes](../../releases), complete | Works in the game |
| [Harley Street Glide](mods/street-glide/MOD.md) | New bike with a mesh converted from a GTA V mod | No: the mesh belongs to other people, and its GTA V page says it comes from the game The Crew 2. Only the code is here | Works in the game. Gauges and dash screen still to be confirmed up close |
| [Ronco Harley](mods/ronco-harley/MOD.md) | Harley engine sound on the Heritage and the Street Glide | Not yet: the recordings come from someone else's GTA V sound pack. Only the code is here | Being tested in the game. Still in Portuguese |

The Heritage does not need the other two.

## Parts

All of them are on the Heritage.

| Part | What it is |
|---|---|
| [heritage-crash-bar](parts/heritage-crash-bar/remodel.py) | Crash bar in the shape of the Harley Heritage ones: narrow at the top, with a 90-degree step to rest the foot. Lives in the bike's main model (`sovereign107`) |
| [heritage-touring-backrest](parts/heritage-touring-backrest/remodel.py) | Passenger backrest with a large cushion, a medallion and a straight luggage rack, from `sissybar_allbk_02` |
| [heritage-saddlebags](parts/heritage-saddlebags/remodel.py) | Studded leather saddlebags in place of the bags of Rear 2. New mesh, written by `tools/new_mesh.py` |
| [heritage-saddlebag-rails](parts/heritage-saddlebag-rails/remodel.py) | Rails around the bags of Rear 2: hidden, or chromed with `WITH_RAILS = True` |
| [heritage-tall-handlebar](parts/heritage-tall-handlebar/remodel.py) | Handlebar 18 cm taller on the Sovereign, chromed. The rider's hands follow it |

## Folders

| Folder | What is in it |
|---|---|
| `install.bat` | Builds and installs a bike. In the download it uses the Python that comes with it |
| `mods/<name>/` | A complete mod, with its own `MOD.md` |
| `parts/<name>/` | A remodeled part: `part.json` (where it comes from in the game) and `remodel.py` (what changes in it) |
| `tools/` | `gta.py` (commands), `mesh.py` (changes a mesh), `zft.py` and `new_mesh.py` (write new meshes and textures), `gtav.py` (reads GTA V models), `zones.py` (reads the finishes), `install.py` and `setup.py` (what `install.bat` runs), `package.py` (makes the download) |
| `third_party/bike-installer/` | The Bike Installer source code (GNU GPL v3), which reads the game's records and writes the shared tables |
| `tests/` | Tests that do not need the game: `python -m unittest discover tests` |
| `local/` | Only on your PC, outside Git: paths, name list and everything that comes out of the game |

## Remodel a part

This is for making mods. To use them, see [Install the Heritage](#install-the-heritage).

1. Python 3.10 or newer, and `python -m pip install -r requirements.txt`.
2. [vicerpf](https://github.com/0x000NULL/vicerpf) 0.8.0 or newer.
3. Copy `config.example.json` to `local/config.json` and fill in the paths.
4. Once only, build the name list, which lets the search find parts by name (takes several minutes):
   `vicerpf --names local/names.txt names build "<game folder>" --offline`

```
python tools/gta.py search "sovereign107*"
python tools/gta.py extract levels.rpf/.../sovereign107_handlebars_stock_hi.zft heritage-tall-handlebar
python tools/gta.py measure heritage-tall-handlebar
python tools/gta.py remodel heritage-tall-handlebar
python tools/gta.py preview heritage-tall-handlebar
python tools/gta.py check heritage-tall-handlebar
```

`extract` brings the near, mid and far versions. `preview` makes a 3D page with before, after and both together. None of these
commands writes to the game folder or to the mods folder.

In `remodel.py`, x points right, y forward and z up, in meters. What helps:

- `piece.loose_pieces()`: splits a piece into the bits that do not touch each other.
- `piece.deform(f, which)`: moves the vertices and fixes the normals.
- `sweep(points, old_line, new_line)`: changes the path of a tube without changing its thickness.
- `sweep(..., cut)`: the same for tubes that meet in the middle of the part, like a hoop.
- `smooth(x, a, b)`: smooth passage from 0 to 1.

In `part.json`, `finishes` says how each zone of the model looks on the 3D page (chrome, rubber...). It is chosen by hand,
comparing with the game, and changes nothing in the part. `zones` moves a zone of the part to the finish of another
(`{"187": 12}` = the rails become chrome). That does change the part in the game, but only inside a mod that makes the swap, like the
Heritage.

`python tools/catalog.py` builds a page with the touring parts the Sovereign already has, each one on the bike.

## Limits

- `_mid` models may have a second level of detail that vicerpf does not convert. `remodel` does not reach it: see
  `mods/harley-davidson-heritage/lods.py`.
- `remodel` changes the shape, not the amount: vertices, triangles and materials stay the same. For a new shape in place of a part,
  see `tools/new_mesh.py` and the saddlebags.
- The bones do not move. `tools/grips.py` moves the rider's hands, the throttle and the levers.
- `check` proves that the file is accepted, not how it looks in the game.

## License

The code here is free software under the [GNU GPL v3](LICENSE), like the Bike Installer it uses. You may share and change it under the same
license, without any warranty.

This is a fan project, not made or endorsed by Rockstar Games, Take-Two or Harley-Davidson. The photos are screenshots of the game, and
the game, its files and the names and logos belong to their owners. The license does not cover them, nor models made by other people.
