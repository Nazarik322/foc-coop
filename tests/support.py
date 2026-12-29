"""Allow individual Windows harnesses to run from any working directory."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from project import PRODUCT, VERSION, vcvars

if not __debug__:
    raise RuntimeError("These tests require Python assertions")
