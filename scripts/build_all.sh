#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 scripts/make_color.py
python3 scripts/patch_firmware.py
python3 scripts/build_stage3.py
python3 scripts/pack_release.py
python3 scripts/test_all.py
python3 scripts/verify_release.py
