# Installing a bike in VODKA

For story mode, offline, on game version 1.0.2.1. Do not use mods online.

> **About VODKA.** Its author ended the project on December 24, 2026, after its GitHub page was taken down for copyright. There is no
> official download any more, and copies offered on other sites have carried malware. This guide is for people who already have it
> installed. It does not say where to get VODKA or the game.

## 1. What you need

| What | Where it goes | Needed for |
|---|---|---|
| Your own copy of the game, already running in VODKA | Its own folder, the one with `data.rpf` in it | Both bikes |
| [Python](https://www.python.org/downloads/) 3.10 or newer. Tick "Add python.exe to PATH" when installing | Installed in Windows | Both bikes |
| [ViceHook](https://github.com/0x000NULL/vicehook/releases) 0.16.0 or newer. Its zip also brings `vicerpf.exe` | Follow its own instructions. Keep the `vicerpf` folder anywhere | Both bikes: the bike's name on screen, and reading the game files |
| `carloader.dll` 0.3.0, which comes with [Czft](https://github.com/Lqpv/Czft). Its author does not allow re-uploads, so it is not here | The `mods` folder beside `vodka.exe` | Both bikes |
| A mod menu that spawns vehicles by name, such as ViceHook's own menu | The `mods` folder | Both bikes |
| [Street Glide Special 2018](https://www.gta5-mods.com/vehicles/harley-davidson-flhxs-street-glide-special-2018-addon-replace-fivem) v0.4 for GTA V | Copy its `_hi.yft` and `.ytd` files to `local/sources/street-glide/`, inside the unzipped folder | Street Glide only |
| `vcpdbike.bikepack`, from the VCPD Cruiser mod for GTA VI. We know of no public page for it, so without that file the Street Glide cannot be built | Anywhere | Street Glide only |
| [Blender](https://www.blender.org/download/) 5 | Installed in Windows | Street Glide only |

If this is your first bike, start with the Heritage: it needs nothing from the Street Glide rows.

## 2. Get this repository

1. Open the [releases page](../../../releases) and download `buka-mod-library-<version>.zip`.
2. Unzip it to a normal folder with a short path, such as `C:\bikes`. Do not run it from inside the zip.

## 3. Build and install

1. Close the game.
2. Double-click `install.bat`. Windows may show a warning, because the file is not signed.
3. Choose the bike.
4. The first time, it asks for these paths. Paste each one and press Enter:
   - the **game folder**, the one with `data.rpf` in it;
   - **`vicerpf.exe`**;
   - the **`mods` folder** beside `vodka.exe`. In the VODKA launcher: **Mods → Folders → Open folder**;
   - for the Street Glide, **`vcpdbike.bikepack`**.
5. Wait. The first time it lists the names in your game, which takes several minutes. After that it builds and checks the bike.
6. When it asks `Install ... ? (y/n)`, type `y`.

It copies whatever it is about to change to a `_backup_...` folder beside the `mods` folder. If anything goes wrong during the
installation, it puts everything back.

## 4. Ride it

1. Start VODKA and load story mode.
2. Open your mod menu and find the option to spawn a vehicle by name.
3. Type `heritage` or `stglide`, in small letters.

## Good to know

- **The Heritage also changes the game's own Sovereign.** Its handlebar, backrest and saddlebags replace game parts, so any Sovereign
  that uses those parts shows them too. Uninstalling undoes it.
- **The Harley badges are not included.** They come from the Real Car Logos mod. On our PC that mod only
  worked with `s21carloader.dll`, from the Bullet 350 mod, turned off.
- **The Street Glide mesh was made by someone else** for GTA V. Build it for your own use, and do not share the result without the
  author's permission.

## Uninstall

Close the game, run `install.bat` and choose option 3 or 4. The other bikes stay as they are.

## If something goes wrong

| What you see | What to do |
|---|---|
| `carloader.dll is not in ...` | Copy `carloader.dll` 0.3.0 to the `mods` folder and run it again |
| `The game is open` | Close the game and wait a few seconds |
| `Could not extract ...` | The game version is probably not 1.0.2.1, or the game folder is wrong. Delete `local\config.json` to be asked again |
| The bike does not spawn | Look at **System → Logs** in the VODKA launcher to see whether `carloader.dll` was loaded |
| The bike spawns but its name does not show | ViceHook is missing or older than 0.16.0 |
| The game fails to start after installing | Uninstall the bike. If that is not enough, copy the contents of the newest `_backup_...` folder back into `mods` |

## Command line

```
install.bat heritage
install.bat street-glide
install.bat heritage --build-only
install.bat heritage --uninstall
```
