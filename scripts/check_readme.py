"""Fail if the README block between the results markers differs from `sase report`."""
import sys
from pathlib import Path

readme = (Path(__file__).resolve().parent.parent / "README.md").read_text()
start, end = "<!-- results:start -->\n", "<!-- results:end -->"
block = readme.split(start, 1)[1].split(end, 1)[0]
want = Path(sys.argv[1]).read_text()
if block.strip() != want.strip():
    sys.exit("README results block is out of date: run `sase report` and paste it between the markers")
print("README results block matches")
