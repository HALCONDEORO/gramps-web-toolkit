"""sheet: many saved views on one page, to triage before reading them one by one.

One thumbnail per view, its file name under it, and the count of rows and columns printed. Offline: it reads
files already saved and writes one PNG. Needs Pillow.
"""
from __future__ import annotations

from pathlib import Path

DEFAULT_COLS = 5  # five across fills a screen and keeps the names readable
THUMB_WIDTH = 320  # a view at this width shows whether the page is a register, a table or a title page
LABEL_HEIGHT = 18  # the line the file name sits in, under its view
MAX_VIEWS = 200  # a sheet is for triage, not an archive
MAX_COLS = 12


def plan(count: int, cols: int) -> tuple[int, int]:
    """(rows, columns) of a sheet of `count` views at `cols` per row: the last row may be short."""
    if count < 1:
        raise SystemExit("gwt-fetch sheet: no images given")
    if not 1 <= cols <= MAX_COLS:
        raise SystemExit(f"gwt-fetch sheet: --cols is from 1 to {MAX_COLS}, got {cols}")
    return -(-count // cols), cols


def label(stem: str, width: int) -> str:
    """The file name under a view, cut to the room it has: an ellipsis says it was cut, so a short name is not
    mistaken for the whole one."""
    keep = max(1, width // 7)  # the built-in font fits about seven pixels to a character
    return stem if len(stem) <= keep else stem[: keep - 1] + "…"


def sheet(args) -> int:
    from PIL import Image, ImageDraw
    names = [Path(name) for name in args.images]
    if len(names) > MAX_VIEWS:
        raise SystemExit(f"gwt-fetch sheet: {len(names)} views is more than the {MAX_VIEWS} one sheet holds; "
                         f"make two sheets")
    if not 32 <= args.width <= 2000:
        raise SystemExit(f"gwt-fetch sheet: --width is from 32 to 2000 px, got {args.width}")
    rows, cols = plan(len(names), args.cols)
    cells = []
    for name in names:
        try:
            with Image.open(name) as im:
                im = im.convert("RGB")
                cells.append((name, im.resize((args.width, max(1, round(im.height * args.width / im.width))),
                                              Image.LANCZOS)))
        except OSError as exc:
            raise SystemExit(f"gwt-fetch sheet: {name}: {exc}") from None
    cell_height = max(im.height for _, im in cells)
    canvas = Image.new("RGB", (cols * args.width, rows * (cell_height + LABEL_HEIGHT)), "white")
    draw = ImageDraw.Draw(canvas)
    for index, (name, im) in enumerate(cells):
        x, y = (index % cols) * args.width, (index // cols) * (cell_height + LABEL_HEIGHT)
        canvas.paste(im, (x, y))
        draw.text((x + 2, y + cell_height + 2), label(name.stem, args.width), fill="black")
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"gwt-fetch sheet: {out} exists; not overwritten")
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out, "PNG")
    print(out)
    print(f"{len(cells)} views, {rows} rows, {cols} columns")
    return 0


def run(args, client=None) -> int:
    return sheet(args)
