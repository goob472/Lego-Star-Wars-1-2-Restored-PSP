#!/bin/sh
# One command on an Apple Silicon Mac:  sh tools/mac/build_setup_mac.sh   ->  dist/LSW1-2-Restored-PSP-Setup-macOS/Setup.app + .zip
# Needs: Xcode command line tools (xcode-select --install) and Python 3.14 (python.org installer, or brew
#        install python@3.14). PYTHON=/path/to/python3.14 picks another one. Setup.app needs at least the macOS that Python was
#        built for: Homebrew's is built for this Mac's own version, python.org's for older ones too (printed at the end).
set -e
cd "$(dirname "$0")/../.."
[ "$(uname -s)" = Darwin ] || { echo "run this on a Mac"; exit 1; }
xcode-select -p >/dev/null 2>&1 || { echo "install the command line tools first: xcode-select --install"; exit 1; }
PYTHON="${PYTHON:-python3.14}"
"$PYTHON" -c 'import sys; assert sys.version_info >= (3, 12)' || { echo "$PYTHON is too old (see the top of this file)"; exit 1; }
[ -x tools/venv-mac/bin/python ] || "$PYTHON" -m venv tools/venv-mac
tools/venv-mac/bin/python -m pip install -q --disable-pip-version-check numpy==2.5.5 pillow==13.0.0 pyinstaller==6.22.3 PySide6-Essentials==6.12.1
sh tools/mac/build_tools.sh build_setup/mac/bin
tools/venv-mac/bin/python tools/build_setup.py
echo "Setup.app needs macOS $(find dist/LSW1-2-Restored-PSP-Setup-macOS/Setup.app -type f \( -name '*.dylib' -o -name '*.so' -o -name 'Qt*' -o -name Python \) -exec vtool -show-build {} \; 2>/dev/null | awk '$1 == "minos" {print $2}' | sort -V | tail -1) or newer"
