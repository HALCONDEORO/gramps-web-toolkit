"""columns: the boxes of a page in the order it is read, so a two-column index is not read across.

An index printed in two columns is read down the left column and then down the right; a reader who takes the page
in one look reads straight across the gutter and loses a line. This finds the gutters by the ink that is not
there, cuts the page into columns, and gives each column's box in reading order. Offline; needs Pillow.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

GUTTER = 0.02  # a run of empty columns this wide, as a share of the page, is a gutter
COLUMN = 0.05  # a column narrower than this is a margin or a speck, not a column
INK = 0.02  # a column counts as empty below this share of the page's busiest column


def columns_of(im, gutter: float = GUTTER, narrowest: float = COLUMN) -> list[tuple[int, int, int, int]]:
    """The box of each column, left to right: (x, y, w, h) with y and h taken from the ink that column holds."""
    grey = im.convert("L")
    width, height = grey.size
    data = grey.load()
    step_y = max(1, height // 200)
    ink = [sum(255 - data[x, y] for y in range(0, height, step_y)) for x in range(width)]
    busiest = max(ink) if ink else 0
    if not busiest:
        return []
    floor = busiest * INK
    runs, start = [], None
    for x, value in enumerate(ink):
        if value > floor and start is None:
            start = x
        elif value <= floor and start is not None:
            runs.append((start, x))
            start = None
    if start is not None:
        runs.append((start, width))
    # dos manchas separadas por menos de un canalon son la misma columna (el hueco entre dos palabras)
    merged = []
    for run in runs:
        if merged and run[0] - merged[-1][1] < width * gutter:
            merged[-1] = (merged[-1][0], run[1])
        else:
            merged.append(run)
    boxes = []
    for x0, x1 in merged:
        if x1 - x0 < width * narrowest:
            continue
        rows = [y for y in range(height) if any(255 - data[x, y] > 40 for x in range(x0, x1, max(1, (x1 - x0) // 20)))]
        if not rows:
            continue
        boxes.append((x0, rows[0], x1 - x0, rows[-1] - rows[0] + 1))
    return boxes


def run(args, _client) -> int:
    from PIL import Image
    out = []
    for name in args.images:
        path = Path(name)
        try:
            with Image.open(path) as opened:
                im = opened.convert("RGB")
        except OSError as exc:
            raise SystemExit(f"gwt-fetch columns: {path}: {exc}") from None
        boxes = columns_of(im, args.gutter, args.narrowest)
        out.append({"file": path.name, "columns": [{"x": x, "y": y, "w": w, "h": h} for x, y, w, h in boxes]})
        print(f"{path.name}\t{len(boxes)}\t" + " ".join(f"{x},{y},{w},{h}" for x, y, w, h in boxes))
    if args.json:
        print(json.dumps(out, ensure_ascii=False))
    return 0
