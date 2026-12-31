"""useful: the box of a page that holds writing, so a crop cuts paper and never text.

A crop is taken as fractions of the view, chosen by eye from a thumbnail, and the act does not sit in the same
place on two views of one book: the frame a flatbed leaves is a black border of another width, the sheet is
another size, and the writing starts lower on a left-hand page than on a right-hand one. A crop taken that way
cuts the first line of one act and leaves a hand's width of margin on the next.

This measures the page instead of guessing its fractions. The sheet is the part of the view that is mostly paper,
so the black frame a scanner leaves is not part of it, and the writing is the ink inside that sheet, so the box is
the writing and not the paper around it. The box comes back in the pixels of the file, ready for `crop --box`.

A row of one or two dark pixels is dust or a scratch and does not move the box. A sheet with no ink on it is not a
sheet with a small box: it says `blank` and exits 1, and a view with no paper at all (a refusal saved as an image,
a photograph of a dark room) says `no page`. Neither is a crop.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from .locate import Unreadable

COLUMNS = ["file", "x", "y", "w", "h", "page", "verdict"]
PAPER_SHARE = 0.95  # the light end of the view: the grey level of its paper, white scan or grey one
PAGE_SHARE = 0.2  # a row or a column this much paper belongs to the sheet; a frame row carries none
INK_DROP = 30  # grey levels below the paper at which a pixel is ink and not the paper's own shade
INK_MIN = 3  # dark pixels a row or a column needs before it is writing and not a speck
MARGIN = 0  # pixels added around the box unless the run asks for more


def _span(profile, share: float):
    """The first and last index of a profile that reach `share`: the sheet's own span, a dip inside it aside."""
    hits = [i for i, value in enumerate(profile) if value >= share]
    return (hits[0], hits[-1]) if hits else None


def _span_count(counts, span, least: int):
    """The first and last index inside `span` whose count reaches `least`: where the writing starts and ends."""
    hits = [i for i in range(span[0], span[1] + 1) if counts[i] >= least]
    return (hits[0], hits[-1]) if hits else None


def _grow(box, margin: int, page):
    """A box with `margin` pixels around it, never reaching outside the sheet it belongs to."""
    if margin <= 0:
        return box
    x0 = max(page[0], box[0] - margin)
    y0 = max(page[1], box[1] - margin)
    x1 = min(page[0] + page[2] - 1, box[0] + box[2] - 1 + margin)
    y1 = min(page[1] + page[3] - 1, box[1] + box[3] - 1 + margin)
    return (x0, y0, x1 - x0 + 1, y1 - y0 + 1)


def measure(im, margin: int = MARGIN) -> dict:
    """The sheet's box and the writing's box, in the pixels of the image given.

    The sheet is found first, from the rows and columns that carry paper at all, so the frame around a scan is
    left out before any ink is looked for: a frame row is dark from edge to edge and a row of the sheet is not,
    however dense the act written on it. The ink is then found inside the sheet alone, and a row or a column of it
    counts as writing only when it carries `INK_MIN` dark pixels, which is what keeps dust out of the box."""
    from .quality import _percentile
    width, height = im.size
    if not width or not height:
        return {"verdict": "no page", "page": None, "box": None}
    data = im.tobytes()  # one byte per pixel in L mode
    hist = im.histogram()
    lit = [level for level, count in enumerate(hist) if count]
    if not lit or lit[-1] - lit[0] < INK_DROP:  # one flat shade: no paper and no ink to tell apart
        return {"verdict": "no page", "page": None, "box": None}
    paper = _percentile(hist, width * height, PAPER_SHARE)
    cut = paper - INK_DROP
    light_rows = [0] * height
    light_cols = [0] * width
    for y in range(height):
        row = data[y * width:(y + 1) * width]
        for x, value in enumerate(row):
            if value > cut:
                light_rows[y] += 1
                light_cols[x] += 1
    page_rows = _span([count / width for count in light_rows], PAGE_SHARE)
    page_cols = _span([count / height for count in light_cols], PAGE_SHARE)
    if page_rows is None or page_cols is None:
        return {"verdict": "no page", "page": None, "box": None}
    page = (page_cols[0], page_rows[0], page_cols[1] - page_cols[0] + 1, page_rows[1] - page_rows[0] + 1)
    ink_rows = [0] * height
    ink_cols = [0] * width
    for y in range(page_rows[0], page_rows[1] + 1):
        row = data[y * width + page_cols[0]:y * width + page_cols[1] + 1]
        for x, value in enumerate(row, start=page_cols[0]):
            if value <= cut:
                ink_rows[y] += 1
                ink_cols[x] += 1
    ink_row_span = _span_count(ink_rows, page_rows, INK_MIN)
    ink_col_span = _span_count(ink_cols, page_cols, INK_MIN)
    if ink_row_span is None or ink_col_span is None:
        return {"verdict": "blank", "page": page, "box": None}
    box = (ink_col_span[0], ink_row_span[0],
           ink_col_span[1] - ink_col_span[0] + 1, ink_row_span[1] - ink_row_span[0] + 1)
    return {"verdict": "box", "page": page, "box": _grow(box, margin, page)}


def _scaled(box, scale: float):
    """A box measured on the copy, in the pixels of the file it came from."""
    if box is None:
        return None
    return tuple(int(round(value * scale)) for value in box)


def read(path: Path, margin: int = MARGIN) -> dict:
    """The measurement of one saved view, in its own pixels: `verdict`, `page` and `box`."""
    from .quality import _load_measured
    im, scale = _load_measured(path)
    copy_margin = int(round(margin / scale)) if margin else 0
    got = measure(im, copy_margin)
    return {"verdict": got["verdict"], "page": _scaled(got["page"], scale), "box": _scaled(got["box"], scale)}


def _cell(box) -> str:
    return "x".join(str(value) for value in box) if box else ""


def run(args, _client) -> int:
    path = Path(args.image)
    if not path.is_file():
        print(f"gwt-fetch useful: not a file: {path}", file=sys.stderr)
        return 2
    if args.margin < 0:
        print("gwt-fetch useful: --margin is 0 or more", file=sys.stderr)
        return 2
    try:
        got = read(path, args.margin)
    except Unreadable as exc:
        print(f"gwt-fetch useful: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # not an image at all: a refusal body, a truncated file
        print(f"gwt-fetch useful: cannot read {path}: {exc}", file=sys.stderr)
        return 2
    row = {"file": path.name, "x": "", "y": "", "w": "", "h": "", "page": _cell(got["page"]),
           "verdict": got["verdict"]}
    if got["box"]:
        row["x"], row["y"], row["w"], row["h"] = (str(value) for value in got["box"])
    if args.json:
        print(json.dumps([row], ensure_ascii=False))
    else:
        print("\t".join(COLUMNS))
        print("\t".join(row[c] for c in COLUMNS))
    if got["verdict"] == "box":
        print(f"gwt-fetch useful: writing at {_cell(got['box'])} on a sheet at {_cell(got['page'])}",
              file=sys.stderr)
        return 0
    print(f"gwt-fetch useful: {path.name} has no writing to box ({got['verdict']})", file=sys.stderr)
    return 1


COMMANDS = ("useful",)


def register(sub) -> tuple[str, ...]:
    """Add this command's subparser and answer the names it registered."""
    s = sub.add_parser("useful", help="the box of a page that holds writing, so a crop cuts paper and not text",
                       description="Measure a saved view and answer the box of its writing, in the pixels of the "
                                   "file, ready for `crop --box`. The sheet is found first, so the frame a scanner "
                                   "leaves is not taken for writing, and a row of dust does not move the box. "
                                   "Exit 0 a box, 1 no writing (blank) or no sheet, 2 error. Needs Pillow.")
    s.add_argument("image", metavar="IMG")
    s.add_argument("--margin", type=int, default=MARGIN,
                   help=f"pixels of paper to keep around the writing (default {MARGIN})")
    s.add_argument("--json", action="store_true", help="one JSON array on stdout")
    return COMMANDS
