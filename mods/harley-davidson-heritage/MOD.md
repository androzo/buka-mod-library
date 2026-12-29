# Harley Davidson Heritage

New bike for story mode, made from the game's Sovereign 107. The Sovereign itself still exists. Spawn name: `heritage`. It has the
Sovereign's sound.

![Heritage from the side](../../docs/images/heritage-side.webp)

**Status:** approved in the game on 2026-12-28: black, no drawings, saddlebags at the right size. With the Real Car Logos mod installed, the
badges become "HARLEY-DAVIDSON" and "107 MILWAUKEE-EIGHT". On 2026-12-29 the wheels went back to the factory size.

## What it is made of

| Part | Where it comes from |
|---|---|
| Crash bar | [heritage-crash-bar](../../parts/heritage-crash-bar/remodel.py), inside the bike's model |
| Backrest | [heritage-touring-backrest](../../parts/heritage-touring-backrest/remodel.py), in place of Backrest 2 |
| Rear 2, Windshield 1, Exhaust 2 | Game parts. The stock windshield is taken out of the bike's model, so that there are not two |
| Saddlebags | [heritage-saddlebags](../../parts/heritage-saddlebags/remodel.py): leather with two rows of studs, in place of the bags of Rear 2. New mesh, already working in the game. The reflector comes out black: which code gives red is still unknown |
| Saddlebag rails | [heritage-saddlebag-rails](../../parts/heritage-saddlebag-rails/remodel.py): hidden inside the bags. `WITH_RAILS = True` brings them back, chromed |
| Handlebar | [heritage-tall-handlebar](../../parts/heritage-tall-handlebar/remodel.py), 18 cm taller, chromed. The mirrors and cables, which are in the bike's model, go up with it |
| Tires | The game's whitewall (White Wall III), with the sidewall and tread of the Sovereign version that already comes with it. Rim at 66% of the wheel (was 75%), which makes the sidewall and the white band wider. Wheels at factory size |
| Paint | Black, with the three colors of a stock Sovereign version, no decals, with black leather and details. It spawns clean: the stock version used came with 75% dust, which turned everything brown |
| Engine, exhaust, fork, handlebar and trim | The game's chrome, where the part has that option |

To install it, see [the step by step](../../docs/INSTALL.md): the download has everything, without Python or Blender.

## Build from the source code

Only for changing the bike. With Python installed, `install.bat heritage` does everything. By hand, after the parts have been extracted and remodeled:

```
python mods/harley-davidson-heritage/build.py
python mods/harley-davidson-heritage/check.py
python mods/harley-davidson-heritage/preview.py
python tools/install.py harley-davidson-heritage X:/VODKA/mods
```

Everything except the last command stays in `local/`. `check.py` installs into a test folder and reads the tables back.

## Notes

- **The bike's name is also in an index inside `handlinginfo`**, and written out in its record. `build.py` replaces both.
- **The game only uses the spawn rules** (record `fc1c7000`), with their parent rules, and ignores the version's list. Whatever no rule mentions
  stays at the bike's default. The complete wheels come from a slot of those rules ("Rims"): without it the bike spawns without
  wheels. `build.py` puts a single option in each slot. That is within the game's largest case (30 per rule, 70 with the parents),
  so there are two new parent rules.
- **Rigid new mesh:** after the vertices of each group comes a list with the bone of each group, and the `0x4000` flag says it exists. Every
  rigid Sovereign mesh read so far has it. Without the list the saddlebags looked blurred. `new_mesh.py` writes it.
- **The backrest, saddlebags, rails and handlebar also apply to the Sovereign.** They replace the files of Backrest 2, Rear 2 and the
  Stock Handlebars, so every Sovereign with those parts changes too. The pack only carries the bike's three main models.
- **The rider's hands** go to four shapes stored in the handlebar model, which vicerpf does not move. `tools/grips.py` raises the shapes
  and the lever and throttle bones. In the game the hands stay in place.
- **Tire width:** the wheel is not in the bike's model. The game sets the width, with part adjustments ([Wheel Width (Front)] and (Rear)).
  vicerpf draws that of the first stock version, which has -6 cm at the front (7.7 cm of tire). The Heritage does not carry that
  adjustment, so by calculation it has about 14 cm at the front and 20 at the rear.
- **Tire size:** it once had wheels 2.5 cm larger at the front (`a9e12a19`) and 1.25 cm at the rear (`0089a21f`), and they were too big. More
  than 2.5 cm at the front goes into the fender, and more than 1.25 cm at the rear goes into the bodywork.
- **Whitewall width:** White Wall III is the widest of the game's three and, judging by the texture, paints the whole sidewall.
- **Three parts have no chrome in the game:** two on the engine and one trim. They keep the stock finish.
- **The chrome of the crash bar and the rails** comes from moving both from zone 187 to zone 12, that of the chrome trim on the tank and
  fenders. The link between zone and finish was seen by eye, not read from the file.
- The second level of detail of the `_mid` models gets the same shapes (`lods.py`) but keeps the old normals: from far away, the light on
  the tubes may look slightly different.
- **There are two decal slots:** `805d8f10`, which takes the plain one, and `46268fee`, which brings the white drawing and stays empty (`empty`,
  in `bike.json`).
- The name on screen depends on the script in `name/` (ViceHook 0.16.0 or newer). The bike works without it.
- It needs `carloader.dll` 0.3.0.
