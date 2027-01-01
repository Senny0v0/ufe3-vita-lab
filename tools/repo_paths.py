"""Public inputs relative to this checkout, independent of the working directory."""
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
ROOT = TOOLS_DIR.parent
SRC = ROOT / "src"
PATCHES = ROOT / "patches"
BATTLE_CSV = ROOT / "data" / "battle.csv"
NATIVE_MANIFEST = TOOLS_DIR / "native.json"
VITA2D_LICENSE = ROOT / "libvita2d-license.txt"
