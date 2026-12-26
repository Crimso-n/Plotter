#!/bin/bash
# Builds "dist/Drawing Robot.exe" on Linux: the Windows version of Python packs the program, run by Wine.
# Needs: apt-get install wine64 wine xvfb. The first run fetches Python and the packages into ../.build/win.
# On Windows itself two commands do the same, see drawing_robot.spec.
set -e
cd "$(dirname "$0")"
WIN=${WIN:-$(realpath -m ../.build/win)}
if [ ! -e "$WIN/py/tools/python.exe" ]; then
    mkdir -p "$WIN/py"
    curl -sSf -o "$WIN/py.nupkg" https://api.nuget.org/v3-flatcontainer/python/3.12.10/python.3.12.10.nupkg
    python3 -m zipfile -e "$WIN/py.nupkg" "$WIN/py"
    # what pip would add by itself on Windows is named here
    grep -v '^#\|pytest' requirements.txt | xargs python3 -m pip install -q --no-deps --platform win_amd64 --python-version 312 --only-binary=:all: \
        --target "$WIN/py/tools/Lib/site-packages" shiboken6==6.8.3 pyinstaller-hooks-contrib altgraph pefile pywin32-ctypes packaging setuptools
fi
# a clean environment: long variables make Wine crash
timeout 600 xvfb-run -a env -i HOME="$HOME" PATH=/usr/bin:/bin LANG=C.UTF-8 DISPLAY="$DISPLAY" WINEPREFIX="$WIN/prefix" WINEARCH=win64 WINEDEBUG=-all \
    WINEDLLOVERRIDES="winemenubuilder.exe=d;mscoree=d;mshtml=d" PYTHONUTF8=1 \
    sh -c 'wine "$0" -m PyInstaller --noconfirm --log-level WARN drawing_robot.spec' "$WIN/py/tools/python.exe" </dev/null 2>&1 | cat
ls -l "dist/Drawing Robot.exe"
