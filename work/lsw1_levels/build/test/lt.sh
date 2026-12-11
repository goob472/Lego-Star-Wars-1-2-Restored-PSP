#!/bin/sh
cd "$(dirname "$0")/../../../.." && exec tools/venv/Scripts/python.exe work/lsw1_levels/build/test/lt.py "$@"
