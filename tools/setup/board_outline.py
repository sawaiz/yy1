"""Stores a board's outline for the PCB map, from its KiCad file. The web page can do the same: Choose, then Add a board drawing.

    python tools/setup/board_outline.py BOARD.kicad_pcb yy1/boards/NAME.json
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from yy1.outline import read  # noqa: E402

if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    made = read(Path(sys.argv[1]).read_text(encoding="utf-8"))
    Path(sys.argv[2]).write_text(json.dumps(made, separators=(",", ":")) + "\n")
    print("%d parts, %d lines" % (len(made["parts"]), sum(len(p) - 1 for p in made["lines"])))
