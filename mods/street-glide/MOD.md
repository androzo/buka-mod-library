# Harley Street Glide

New bike for GTA VI story mode, separate from the game's own. Spawn name: `stglide`.

![Street Glide from the front](../../docs/images/street-glide-front.webp)

**Status:** works in the game. The version of 2026-12-29 shows up whole, with a smooth fairing and the dash lit. The gauge numbers and the
dash screen still have to be confirmed up close, in first person.

## Where it comes from

- **Mesh and textures:** the GTA V mod
  [Street Glide Special 2018](https://www.gta5-mods.com/vehicles/harley-davidson-flhxs-street-glide-special-2018-addon-replace-fivem)
  v0.4, made by someone else. For personal use only: publishing the result needs its author's permission and credit. None of its
  files are in this repository.
- **Template** (skeleton, physics, materials and records): the VCPD Cruiser pack. Its mesh and siren are not kept. Its model is based on
  "Harley-Davidson FLHTP-Electra Glide Police L.A." by [everhard](https://sketchfab.com/everhard), CC BY 4.0.
- **Wheels, sound and physics:** the ones the template uses, from GTA VI.

## Build

Copy the bike's `_hi.yft` and `.ytd` to `local/sources/street-glide/`. In `local/config.json`, `vcpd_template` is the path of
`vcpdbike.bikepack`. Then `install.bat street-glide` does everything. By hand:

```
python mods/street-glide/prepare.py
blender --background --factory-startup --python mods/street-glide/reduce.py -- local/bikes/stglide/pieces.npz local/bikes/stglide/levels.npz 75000 22000 9000
python mods/street-glide/smooth.py
python mods/street-glide/build.py
python mods/street-glide/check.py
python mods/street-glide/preview.py
python tools/install.py street-glide X:/VODKA/mods
```

The pack goes to `local/bikes/stglide/stglide.bikepack`, and the 3D page to `local/preview/street-glide.html`. `name/` shows the
bike's name in the game.

## What is different from the original

- 93% scale, so that the wheel axles land where those of the VI bike are.
- Black fairing in a plain material: the game's paints do not work on a new bike (it came out white), so its color cannot be changed in the
  mod shop.
- Smoother fairing and front: the GTA V facets are about 6 cm wide, and with a low sun each one shone differently.
- No rear antenna and no license plate. The dash needles do not move.
- In the far version, the headlight does not have the glass that lights up.
