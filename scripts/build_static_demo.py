"""Build the static synthetic demo for GitHub Pages: python scripts/build_static_demo.py [out-dir]

Default out-dir: site/ (ignored by git). See billright/site.py for what the pages contain.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from billright import site  # noqa: E402

if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "site"
    print(f"Static demo written to {site.build(ROOT, out)}")
