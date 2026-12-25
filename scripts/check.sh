#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
python3 -B scripts/check_frame.py
node scripts/check-preview.mjs
