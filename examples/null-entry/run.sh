#!/bin/sh
# The null entry: output a copy of the domain shell, which is always a valid model.
# Usage: run <input-dir> <output-dir>
set -eu

if [ "$#" -ne 2 ]; then
    echo "usage: run <input-dir> <output-dir>" >&2
    exit 2
fi
in_dir=$1
out_dir=$2

# Write to a temporary file in the output directory, then rename it over
# domain.pddl, so domain.pddl is never half-written.
tmp=$(mktemp "$out_dir/.domain.pddl.XXXXXX")
cp "$in_dir/domain.pddl" "$tmp"
chmod 644 "$tmp"
mv "$tmp" "$out_dir/domain.pddl"
