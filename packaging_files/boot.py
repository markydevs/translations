"""Start the bundled application with an isolated interpreter."""

import runpy
import sys
from pathlib import Path

root = Path(__file__).resolve().parent
sys.path[:0] = [str(root / "src"), str(root / "site")]
if "--cli" in sys.argv:
    sys.argv.remove("--cli")
    name = "translation.py"
else:
    name = "app.py"
runpy.run_path(str(root / "src" / name), run_name="__main__")
