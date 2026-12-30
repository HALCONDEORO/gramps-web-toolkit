"""page_map: the columns of a tabulated page, so a reader looks where the datum is.

A padrón, an index or a census is a page ruled into columns: the name, the age, the estado, the house number.
Read as prose they are a blur, and a crop taken by eye lands on the wrong one. This finds the columns as the
vertical corridors where the page carries no ink, and says how wide each one is and how much ink it holds.

Nothing here reads a letter: a column is a place on the page, and which datum sits in it is the reader's to
say. A page with no corridor wide enough comes back as one column, which is the honest answer for a page of
prose, and a page whose ruling lines sit inside the corridors keeps them at the edge of a column.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from .locate import Unreadable

INK = 128  # grey level under which a pixel counts as ink
EMPTY = 0.01  # a column with less ink than this share of its pixels is a corridor between columns
GAP = 8  # pixels: a corridor narrower than this is a space between words, not a column boundary
NARROW = 2  # a stretch of ink narrower than this many pixels is a speck or a scan line, not a column
COLUMNS = ("left", "right", "width", "ink")


def parse_rows(text: str) -> tuple[float, float]:
    """The band of the page to look at, as two fractions of its height (top, bottom), refused unless they sit
    inside the page and the band has a height."""
    parts = str(text).split(",")
    if len(parts) != 2:
        raise ValueError(f"a band is two fractions of the height, top and bottom, not {text!r}")
    try:
        top, bottom = (float(p) for p in parts)
    except ValueError:
        raise ValueError(f"a band is two fractions of the height, top and bottom, not {text!r}") from None
    if not (0 <= top < bottom <= 1):
        raise ValueError("a band is top,bottom as fractions of the height, inside the page: 0.1,0.9 skips the edges")
    return top, bottom


def profile(im, band=None) -> list[float]:
    """Ink ratio of each column of the page: the share of the pixels in the band that are darker than INK."""
    grey = im.convert("L")
    width, height = grey.size
    top, bottom = (0, height) if band is None else (int(band[0] * height), int(band[1] * height))
    top, bottom = max(0, top), min(height, max(top + 1, bottom))
    data = grey.load()
    step = max(1, (bottom - top) // 200)  # a sample of rows: the map does not need every line
    rows = list(range(top, bottom, step))
    return [sum(1 for y in rows if data[x, y] < INK) / len(rows) for x in range(width)]


def columns(im, band=None, gap: int = GAP, empty: float = EMPTY):
    """(left, right, ink) for each column of a tabulated page, left to right.

    Columns are the stretches of ink between corridors, and two stretches separated by a corridor narrower
    than `gap` are one column, because a gap between two words is not a column boundary."""
    width, height = im.size
    ink = profile(im, band)
    found, start = [], None
    for x, value in enumerate(ink):
        if value > empty:
            start = x if start is None else start
            continue
        if start is not None:
            if x - start >= NARROW:
                found.append([start, x])
            start = None
    if start is not None and width - start >= NARROW:
        found.append([start, width])
    merged = []
    for left, right in found:
        if merged and left - merged[-1][1] < gap:
            merged[-1][1] = right
        else:
            merged.append([left, right])
    return [(left, right, round(sum(ink[left:right]) / (right - left), 4)) for left, right in merged]


def run(args) -> int:
    try:
        band = parse_rows(args.band) if args.band else None
        image = Path(args.image)
        if not image.is_file():
            raise Unreadable(f"no such file {image}")
        try:
            from PIL import Image
        except ImportError:
            raise Unreadable("reading columns needs Pillow: pip install 'gramps-web-toolkit[crop]'") from None
        if args.gap < 1:
            raise ValueError("--gap is pixels between columns: one or more")
        with Image.open(image) as im:
            found = columns(im, band, args.gap)
            size = im.size
    except (Unreadable, ValueError, OSError) as e:
        print(f"gwt-fetch columns: {e}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"size": list(size), "band": list(band) if band else None,
                          "columns": [{"left": left, "right": right, "width": right - left, "ink": ink}
                                      for left, right, ink in found]}, ensure_ascii=False, indent=1))
    else:
        print("\t".join(COLUMNS))
        for left, right, ink in found:
            print("\t".join((str(left), str(right), str(right - left), f"{ink:.3f}")))
    if len(found) < 2:
        print("gwt-fetch columns: one column: this page has no corridor wide enough to be a table "
              f"(gap {args.gap} px); a page of prose is not a padrón", file=sys.stderr)
        return 1
    return 0
