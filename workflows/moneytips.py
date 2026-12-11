"""Money Tips local production entry point."""
from pathlib import Path
import runpy
import sys

if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1] / "moneytips_local"
    sys.path.insert(0, str(root))
    runpy.run_path(str(root / "studio.py"), run_name="__main__")
