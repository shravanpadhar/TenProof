import pathlib
import sys

ROOT = pathlib.Path(__file__).parents[1]
for p in (ROOT / "backend", ROOT / "pipeline", ROOT, ROOT / "tests"):
    sys.path.insert(0, str(p))
