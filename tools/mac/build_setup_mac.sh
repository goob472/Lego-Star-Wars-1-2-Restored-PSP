#!/bin/sh
# One command on an Apple Silicon Mac:  sh tools/mac/build_setup_mac.sh   ->  dist/LSW1-2-Restored-PSP-Setup-macOS/Setup.app + .zip
# Needs: Xcode command line tools (xcode-select --install) and Python 3.14 with tkinter (python.org installer, or
#        brew install python@3.14 python-tk@3.14). PYTHON=/path/to/python3.14 picks another one.
set -e
cd "$(dirname "$0")/../.."
[ "$(uname -s)" = Darwin ] || { echo "run this on a Mac"; exit 1; }
xcode-select -p >/dev/null 2>&1 || { echo "install the command line tools first: xcode-select --install"; exit 1; }
PYTHON="${PYTHON:-python3.14}"
"$PYTHON" -c 'import sys, tkinter; assert sys.version_info >= (3, 12)' || { echo "$PYTHON lacks tkinter or is too old (see the top of this file)"; exit 1; }
[ -x tools/venv-mac/bin/python ] || "$PYTHON" -m venv tools/venv-mac
tools/venv-mac/bin/python -m pip install -q --disable-pip-version-check numpy==2.5.5 pillow==13.0.0 pyinstaller==6.22.3
sh tools/mac/build_tools.sh build_setup/mac/bin
tools/venv-mac/bin/python tools/build_setup.py
