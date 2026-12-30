"""page_map: where the parts of a page are, so each reader looks at its own.

A register page is not one thing: a header that names the year and the parish, a body that carries the act, a
margin where a note or an amendment is written, and sometimes a stamp of the archive. A reader that knows
which box is which cuts the header for the year, reads the body for the act and the margin for the note,
instead of guessing a fraction of the sheet for each one.

A padrón, an index or a census is a page ruled into columns: the name, the age, the estado, the house number.
Read as prose they are a blur, and a crop taken by eye lands on the wrong one. This finds the columns as the
vertical corridors where the page carries no ink, and says how wide each one is and how much ink it holds.

Nothing here reads a letter: a box is a place on the page, and which datum sits in it is the reader's to say.
A page with no corridor wide enough comes back as one column, which is the honest answer for a page of prose,
a page whose ruling lines sit inside the corridors keeps them at the edge of a column, and a part the page does
not carry comes back as none rather than as a box over nothing.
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
MERGE_ROWS = 12  # rows of paper closer than this keep two lines in one block; a wider corridor separates parts
MERGE_COLS = 16  # the same, across: a gap between two words does not make two columns
HEADER_SHARE = 0.35  # the header ends in the top third, or the block is the body
MARGIN_SHARE = 0.22  # a margin is narrower than this share of the width
STAMP_DENSE = 0.35  # ink share of a cell that puts it in a stamp
STAMP_SHARE = 0.2  # a stamp is smaller than this share of the page, both ways
CELLS = 16  # the grid a stamp is looked for in
BOXES = ("box", "left", "top", "right", "bottom")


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


def runs(profile, empty: float = EMPTY):
    """(start, end) for each stretch of a profile that carries ink: the blocks a page is made of."""
    found, start = [], None
    for i, value in enumerate(profile):
        if value > empty:
            start = i if start is None else start
        elif start is not None:
            found.append((start, i))
            start = None
    if start is not None:
        found.append((start, len(profile)))
    return found


def merge(blocks, gap: int):
    """The same blocks with the ones closer than `gap` joined: a line of text is not a part of the page."""
    merged = []
    for start, end in blocks:
        if merged and start - merged[-1][1] < gap:
            merged[-1] = (merged[-1][0], end)
        else:
            merged.append((start, end))
    return merged


def _row_ink(data, width, height, step):
    xs = range(0, width, step)
    count = len(xs)
    return [sum(1 for x in xs if data[x, y] < INK) / count for y in range(height)]


def _col_ink(data, width, top, bottom, step):
    ys = range(top, bottom, step)
    count = len(ys)
    return [sum(1 for y in ys if data[x, y] < INK) / count for x in range(width)]


def _stamp(grey, width, height):
    """The box of the densest small block on the page, or None.

    A stamp is a small block of ink much denser than a line of writing, so the page is cut into cells, the
    dense ones are joined into groups, and a group no bigger than STAMP_SHARE of the page, both ways, is the
    stamp. A page of text alone has no such group."""
    data = grey.load()
    cell_w, cell_h = max(1, width // CELLS), max(1, height // CELLS)
    dense = set()
    for gy in range(0, height - cell_h + 1, cell_h):
        for gx in range(0, width - cell_w + 1, cell_w):
            sampled = [(x, y) for y in range(gy, gy + cell_h, max(1, cell_h // 8))
                       for x in range(gx, gx + cell_w, max(1, cell_w // 8))]
            if sum(1 for x, y in sampled if data[x, y] < INK) / len(sampled) > STAMP_DENSE:
                dense.add((gx // cell_w, gy // cell_h))
    best = None
    while dense:
        seed = dense.pop()
        group, stack = {seed}, [seed]
        while stack:
            cx, cy = stack.pop()
            for near in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                if near in dense:
                    dense.discard(near)
                    group.add(near)
                    stack.append(near)
        left = min(c[0] for c in group) * cell_w
        top = min(c[1] for c in group) * cell_h
        right = min(width, (max(c[0] for c in group) + 1) * cell_w)
        bottom = min(height, (max(c[1] for c in group) + 1) * cell_h)
        if right - left > width * STAMP_SHARE or bottom - top > height * STAMP_SHARE:
            continue
        if best is None or len(group) > best[0]:
            best = (len(group), (left, top, right, bottom))
    return best[1] if best else None


def page_map(im):
    """(header, body, margin, stamp) as (left, top, right, bottom) boxes in pixels, or None for a part the page
    does not carry.

    The header is the top block of ink when it ends in the top third and a corridor of paper separates it from
    what follows; the body is the largest block below it; the margin is a narrow strip of ink beside the body
    with a corridor of paper between them; the stamp is a small dense block."""
    grey = im.convert("L")
    width, height = grey.size
    data = grey.load()
    blocks = merge(runs(_row_ink(data, width, height, max(1, width // 200))), MERGE_ROWS)
    header = body = None
    if blocks:
        first = blocks[0]
        if first[1] <= height * HEADER_SHARE and len(blocks) > 1:
            header = first
        rest = blocks[1:] if header else blocks
        if rest:
            body = max(rest, key=lambda block: block[1] - block[0])
    boxes = {"header": None, "body": None, "margin": None, "stamp": None}
    if header:
        boxes["header"] = (0, header[0], width, header[1])
    if body:
        columns = merge(runs(_col_ink(data, width, body[0], body[1], max(1, (body[1] - body[0]) // 200))),
                        MERGE_COLS)
        left, right = 0, width
        if len(columns) >= 2:
            head, tail = columns[0], columns[-1]
            if head[1] <= width * MARGIN_SHARE:
                boxes["margin"] = (head[0], body[0], head[1], body[1])
                columns = columns[1:]
            elif width - tail[0] <= width * MARGIN_SHARE:
                boxes["margin"] = (tail[0], body[0], tail[1], body[1])
                columns = columns[:-1]
            left, right = columns[0][0], columns[-1][1]
        boxes["body"] = (left, body[0], right, body[1])
    boxes["stamp"] = _stamp(grey, width, height)
    return boxes["header"], boxes["body"], boxes["margin"], boxes["stamp"]


def run_map(args) -> int:
    """Print the four boxes of a page, one row each, and exit 1 when the page carries no body at all."""
    try:
        image = Path(args.image)
        if not image.is_file():
            raise Unreadable(f"no such file {image}")
        try:
            from PIL import Image
        except ImportError:
            raise Unreadable("mapping a page needs Pillow: pip install 'gramps-web-toolkit[crop]'") from None
        with Image.open(image) as im:
            boxes = page_map(im)
            size = im.size
    except (Unreadable, OSError) as e:
        print(f"gwt-fetch page-map: {e}", file=sys.stderr)
        return 2
    parts = dict(zip(("header", "body", "margin", "stamp"), boxes))
    if args.json:
        print(json.dumps({"size": list(size), "boxes": {
            name: ({"left": box[0], "top": box[1], "right": box[2], "bottom": box[3]} if box else None)
            for name, box in parts.items()}}, ensure_ascii=False, indent=1))
    else:
        print("\t".join(BOXES))
        for name, box in parts.items():
            print("\t".join([name] + ([str(value) for value in box] if box else ["", "", "", ""])))
    if not parts["body"]:
        print("gwt-fetch page-map: no body: the page carries no block of ink a reader could read", file=sys.stderr)
        return 1
    return 0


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
