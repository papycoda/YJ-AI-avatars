#!/usr/bin/env bash
set -euo pipefail

project_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$project_root"

git submodule sync --recursive
git submodule update --init --recursive

tortoise_dir="$project_root/external/tortoise-tts"
if [ ! -d "$tortoise_dir/.git" ]; then
    git clone https://github.com/jnordberg/tortoise-tts.git "$tortoise_dir"
fi
git -C "$tortoise_dir" fetch origin 5197904660a3d87ceae595ec6d4cd2f1c3a224b8
git -C "$tortoise_dir" checkout 5197904660a3d87ceae595ec6d4cd2f1c3a224b8

python scripts/check_models.py --repositories-only
