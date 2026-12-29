@echo off
rem Builds the mod, checks that Kerosene can see it and tests it in the simulator (without opening the game).
rem Copies nothing to the game. With a word it does one part only, so the tests can run at the same time:
rem compile, sound, mute, ride, original, pops.
setlocal
cd /d "%~dp0"
set P=Ronco Harley
set MOTO=build\vhsim-moto\vhsim-moto.exe build\Release\RoncoHarley.asi
set ME=--result PLAYER_PED_ID=7 --result DOES_ENTITY_EXIST=1 --result IS_PED_IN_ANY_VEHICLE=1 --result GET_VEHICLE_PED_IS_USING=99
rem the models as signed numbers: heritage 0x52CDF4C9A769EAE5, stglide 0xB734C6307B771AB4, sovereign107 0x9E726DFFC8D22DEC
set HER=--result GET_ENTITY_MODEL=5966694228270115557
set STG=--result GET_ENTITY_MODEL=-5245349754447652172
set SOV=--result GET_ENTITY_MODEL=-7029435123018617364
set DRIVE=%ME% --result GET_PED_IN_VEHICLE_SEAT=7
if not "%1"=="" goto %1
:compile
cmake -S . -B build -G "Visual Studio 17 2022" -A x64 || exit /b 1
cmake --build build --config Release --parallel 4 || exit /b 1
for %%E in (kerosene_addon_info kerosene_addon_init kerosene_addon_shutdown kerosene_addon_manifest) do (
  findstr /m /c:"%%E" build\Release\RoncoHarley.asi >nul || (echo MISSING %%E: Kerosene would not see the mod & exit /b 1)
)
if "%1"=="compile" exit /b 0
:sound
build\Release\sound_check.exe build\Release\RoncoHarley.asi || exit /b 1
if "%1"=="sound" exit /b 0
:mute
build\Release\mute_check.exe || exit /b 1
if "%1"=="mute" exit /b 0
:ride
echo --- both bikes, without touching a menu
%MOTO% %DRIVE% %HER% --result GET_ENTITY_SPEED=12.5 --ticks 40 --expect "riding model 52CDF4C9A769EAE5: ronco" --expect "at the handlebars" --expect "ronco: sound ready" || exit /b 1
%MOTO% %DRIVE% %STG% --result GET_ENTITY_SPEED=12.5 --ticks 40 --expect "riding model B734C6307B771AB4: ronco" --expect "at the handlebars" --expect "ronco: sound ready" || exit /b 1
echo --- another bike, the game's Sovereign included, or not the driver: silent
%MOTO% %DRIVE% %SOV% --result GET_ENTITY_SPEED=12.5 --ticks 40 --expect "no ronco" --expect-not "sound ready" || exit /b 1
%MOTO% %ME% %HER% --result GET_PED_IN_VEHICLE_SEAT=8 --ticks 40 --expect-not "at the handlebars" --expect-not "sound ready" || exit /b 1
echo --- switched off
set SIM_ENGINE=later
%MOTO% %DRIVE% %HER% --result GET_ENTITY_SPEED=0 --select "%P%/Ronco" --ticks 60 --expect "ronco off" --expect-not "engine running" || exit /b 1
set SIM_ENGINE=
echo --- silent until the engine has started, but not lost if the game never says it runs
set SIM_ENGINE=off
%MOTO% %DRIVE% %HER% --result GET_ENTITY_SPEED=0 --ticks 40 --expect "at the handlebars" --expect-not "engine running" --expect-not "taken as running" || exit /b 1
%MOTO% %DRIVE% %HER% --result GET_ENTITY_SPEED=12.5 --ticks 40 --expect "engine taken as running" || exit /b 1
set SIM_ENGINE=later
%MOTO% %DRIVE% %HER% --result GET_ENTITY_SPEED=0 --ticks 40 --expect "engine running" --expect-not "taken as running" || exit /b 1
set SIM_ENGINE=
if "%1"=="ride" exit /b 0
:original
set SIM_SOUND_TABLE=1
echo --- silenced by itself; a bike made before is told of
%MOTO% %DRIVE% %HER% --ticks 200 --expect "original engine: silenced" --expect "engine part empty" --expect "crie a moto de novo para tirar" --expect-not "engine part original" || exit /b 1
echo --- back when the ronco goes off, or with its own switch
%MOTO% %DRIVE% %HER% --ticks 200 --select "%P%/Ronco" --ticks 60 --expect "engine part original" --expect "original engine: back" || exit /b 1
%MOTO% %DRIVE% %HER% --ticks 200 --select "%P%/Calar motor original" --ticks 60 --expect "engine part original" --expect-not "ronco off" || exit /b 1
echo --- a bike made afterwards: no notice, and the starter of the package
set SIM_RIDE=after
set SIM_ENGINE=later
%MOTO% %DRIVE% %HER% --result GET_ENTITY_SPEED=0 --ticks 200 --expect "original engine: silenced" --expect "engine running" --expect "] starter" --expect-not "crie a moto de novo" || exit /b 1
set SIM_RIDE=
set SIM_ENGINE=
echo --- the starter too when the engine runs already as the player sits down, and none while it is off
set SIM_RIDE=after
%MOTO% %DRIVE% %HER% --result GET_ENTITY_SPEED=0 --ticks 200 --expect "engine running" --expect "] starter" --expect-not "no starter" || exit /b 1
set SIM_ENGINE=off
%MOTO% %DRIVE% %HER% --result GET_ENTITY_SPEED=0 --ticks 200 --expect "at the handlebars" --expect "original engine: silenced" --expect-not "] starter" --expect-not "engine running" || exit /b 1
set SIM_ENGINE=
echo --- but not on a bike left running, nor on one already moving
set SIM_RIDE=twice
%MOTO% %DRIVE% %HER% --result GET_ENTITY_SPEED=0 --ticks 300 --expect "] starter" --expect "no starter: the engine was left running" || exit /b 1
set SIM_RIDE=after
%MOTO% %DRIVE% %HER% --result GET_ENTITY_SPEED=12.5 --ticks 200 --expect "engine running" --expect-not "] starter" || exit /b 1
set SIM_RIDE=
echo --- no table: nothing is touched, and the ronco plays
set SIM_SOUND_TABLE=none
%MOTO% %DRIVE% %HER% --ticks 300 --expect "ronco: sound ready" --expect "sound table not found" --expect-not "silenced" || exit /b 1
set SIM_SOUND_TABLE=
if "%1"=="original" exit /b 0
:pops
set SIM_SOUND_TABLE=1
set SIM_RIDE=after
%MOTO% %DRIVE% %HER% --ticks 100 --select "%P%/Pops" --select "%P%/Testar pops" --ticks 60 --expect "pops: test" || exit /b 1
set SIM_SPACE=gas
%MOTO% %DRIVE% %HER% --result GET_ENTITY_SPEED=0 --select "%P%/Pops" --ticks 300 --expect "pops: the first" || exit /b 1
%MOTO% %DRIVE% %HER% --result GET_ENTITY_SPEED=0 --ticks 300 --expect "at the handlebars" --expect-not "pops: the first" || exit /b 1
set SIM_SPACE=
%MOTO% %DRIVE% %HER% --result HAS_NAMED_PTFX_ASSET_LOADED=1 --ticks 100 --select "%P%/Pops" --ticks 5 --select "%P%/Testar pops" --ticks 60 --expect "57CE79C1E5D77DA6" --expect "flame: 2 exhausts" || exit /b 1
%MOTO% %DRIVE% %HER% --result HAS_NAMED_PTFX_ASSET_LOADED=1 --ticks 160 --expect "at the handlebars" --expect-not "PTFX" || exit /b 1
if "%1"=="pops" exit /b 0
echo Done: build\Release\RoncoHarley.asi
