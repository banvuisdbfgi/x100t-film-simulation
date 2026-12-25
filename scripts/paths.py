"""Repo-relative paths shared by the build scripts.

Override inputs/build directories with the X100T_INPUTS / X100T_BUILD
environment variables if needed.
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUTS = Path(os.environ.get("X100T_INPUTS", ROOT / "inputs"))
BUILD = Path(os.environ.get("X100T_BUILD", ROOT / "build"))
DATA = ROOT / "data"
