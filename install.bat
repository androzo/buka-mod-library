@echo off
rem Builds a bike from your own copy of the game and installs it in VODKA.
rem The download brings everything in runtime\ and vicerpf\. Only a copy of the source code needs Python on the PC.
rem Double-click it, or run "install.bat --help" to see the options.
setlocal
cd /d "%~dp0"

set "PY="
if exist runtime\python.exe (
  set "PYTHONHOME="
  set "PYTHONPATH="
  set "PYTHONNOUSERSITE=1"
  runtime\python.exe tools\setup.py %*
  goto finish
)
py -3 -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul && set "PY=py -3"
if not defined PY python -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul && set "PY=python"
if not defined PY (
  echo Python 3.10 or newer was not found. Install it from https://www.python.org/downloads/ and run this again.
  set "CODE=1"
  goto end
)

%PY% -c "import sys; sys.path.append(r'local\pylib'); import numpy" >nul 2>nul
if errorlevel 1 (
  echo Installing numpy inside this folder...
  %PY% -m pip install --disable-pip-version-check --quiet --target local\pylib -r requirements.txt
  if errorlevel 1 (
    echo numpy could not be installed. Check your internet connection and run this again.
    set "CODE=1"
    goto end
  )
)

%PY% tools\setup.py %*
:finish
set "CODE=%ERRORLEVEL%"

:end
rem keeps the window open when it was opened with a double click
if "%~1"=="" pause
exit /b %CODE%
