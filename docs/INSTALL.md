# Installing the Harley Davidson Heritage

For story mode, offline, on game version 1.0.2.1. Do not use mods online.

## 1. What you need

- **The game, already running in VODKA.**
- **`carloader.dll` 0.3.0** in the `mods` folder beside `vodka.exe`. It comes with [Czft](https://github.com/Lqpv/Czft). Its author does not
  allow it to be uploaded anywhere else, so it is the one thing we cannot put in the download.
- **A mod menu** that spawns vehicles by name.

That is all. Python, Blender and other bike mods are not needed. [ViceHook](https://github.com/0x000NULL/vicehook/releases) 0.16.0 or newer is
optional: it shows the bike's name on screen.

> **About VODKA.** Its author ended the project on December 24, 2026, after its GitHub page was taken down for copyright. There is no
> official download any more, and copies offered on other sites have carried malware. This guide is for people who already have it
> installed. It does not say where to get VODKA or the game.

## 2. Install

1. Download `harley-davidson-heritage-<version>.zip` from the [releases page](../../../releases). Do not pick "Source code".
2. Unzip it to a normal folder with a short path, such as `C:\bikes`. Do not run it from inside the zip.
3. Close the game and double-click `install.bat`. Windows may show a warning, because the file is not signed.
4. Type `1` and press Enter. It looks for the game folder and the `mods` folder by itself. If it does not find one, it asks: paste the path
   and press Enter.
5. Wait about a minute, while it builds the bike from your copy of the game.
6. When it asks `Install ... ? (y/n)`, check the folder it shows and type `y`.

It copies whatever it is about to change to a `_backup_...` folder beside the `mods` folder. If anything goes wrong during the
installation, it puts everything back. Keep the unzipped folder: it is used to uninstall.

## 3. Ride it

1. Start VODKA and load story mode.
2. Open your mod menu and find the option to spawn a vehicle by name.
3. Type `heritage`, in small letters.

## Good to know

- **The Heritage also changes the game's own Sovereign.** Its handlebar, backrest and saddlebags replace game parts, so any Sovereign
  that uses those parts shows them too. Uninstalling undoes it.
- **The Harley badges are not included.** They come from the Real Car Logos mod. On our PC that mod only
  worked with `s21carloader.dll`, from the Bullet 350 mod, turned off.
- **The Street Glide has no download.** Its mesh belongs to other people. [Its page](../mods/street-glide/MOD.md) explains.

## Uninstall

Close the game, run `install.bat` from the same folder and choose the uninstall option. The other bikes stay as they are.

## If something goes wrong

| What you see | What to do |
|---|---|
| `carloader.dll is not in ...` | Copy `carloader.dll` 0.3.0 to the `mods` folder and run it again |
| `Python 3.10 or newer was not found` | You have the source code, not the download. Get `harley-davidson-heritage-<version>.zip` |
| `The game is open` | Close the game and wait a few seconds |
| `Could not extract ...` | The game version is probably not 1.0.2.1, or the game folder is wrong. Delete `local\config.json` in the unzipped folder to start over |
| The bike does not spawn | Look at **System → Logs** in the VODKA launcher to see whether `carloader.dll` was loaded |
| The bike spawns but its name does not show | ViceHook is missing or older than 0.16.0 |
| The game fails to start after installing | Uninstall the bike. If that is not enough, copy the contents of the newest `_backup_...` folder back into `mods` |

## Command line

```
install.bat heritage
install.bat heritage --build-only
install.bat heritage --uninstall
```
