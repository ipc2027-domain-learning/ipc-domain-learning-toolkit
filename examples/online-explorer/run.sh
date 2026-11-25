#!/bin/sh
# Online explorer. Usage: run <input-dir> <output-dir>
set -eu

if [ "$#" -ne 2 ]; then
    echo "usage: run <input-dir> <output-dir>" >&2
    exit 2
fi
exec python3 /opt/entry/explorer.py "$1" "$2"
