"""Cut a saved image into a box, a grid of tiles or a half, beside the original, with a manifest.tsv row each.

Each piece is a JPEG named after the original and the cut (`0001_pag-1_box-10-20-300-400.jpg`). Its row
uses the same columns as a download: `label` names the cut, the source file and the source's sha256,
`image_url` is the source's URL (or file name) with `#xywh=x,y,w,h` in source pixels, `manifest_url`
is the source's. Never overwrites; re-running skips finished pieces. Needs Pillow.
"""
from __future__ import annotations

import csv
import io
import json
import math
import os
import re
import sys
from pathlib import Path

from .store import COLUMNS, Store, sha256_file


def parse_box(text: str) -> tuple[int, int, int, int]:
    parts = [p.strip() for p in text.split(",")]
    if len(parts) != 4 or not all(re.fullmatch(r"\d+", p) for p in parts):
        raise SystemExit(f"gwt-fetch crop: --box wants x,y,w,h in whole pixels, got {text!r}")
    x, y, w, h = map(int, parts)
    if not w or not h:
        raise SystemExit("gwt-fetch crop: --box width and height must be above 0")
    return x, y, w, h


def parse_frac(text: str) -> tuple[float, float, float, float]:
    parts = [p.strip() for p in (text or "").split(",")]
    try:
        x, y, w, h = (float(p) for p in parts) if len(parts) == 4 else (None,) * 4
    except ValueError:
        x = None
    if x is None or not (0 <= x < 1 and 0 <= y < 1 and 0 < w <= 1 and 0 < h <= 1 and x + w <= 1.0001 and y + h <= 1.0001):
        raise SystemExit(f"gwt-fetch crop: --frac wants x,y,w,h as fractions of the image (0 to 1, the box inside it), "
                         f"got {text!r}")
    return x, y, w, h


def parse_pair(text: str, what: str) -> tuple[int, int]:
    m = re.fullmatch(r"\s*(\d+)\s*[xX×]\s*(\d+)\s*", text or "")
    if not m or not int(m.group(1)) or not int(m.group(2)):
        raise SystemExit(f"gwt-fetch crop: {what} wants AxB, e.g. 2x3, got {text!r}")
    return int(m.group(1)), int(m.group(2))


def scale_box(box, from_size, size):
    """A box measured on an image of from_size, in the pixels of an image of size.

    The edges are scaled, not the width and height, so a box that ends at the preview's edge
    ends at the image's edge instead of rounding one pixel past it.
    """
    (x, y, w, h), (fw, fh), (W, H) = box, from_size, size
    sx, sy = W / fw, H / fh
    x0, y0, x1, y1 = round(x * sx), round(y * sy), round((x + w) * sx), round((y + h) * sy)
    return x0, y0, x1 - x0, y1 - y0


def grid(size, cols: int, rows: int, overlap: float):
    """(name, box) per tile, row by row; each tile reaches `overlap` of its size into its neighbours."""
    W, H = size
    out = []
    for r in range(rows):
        for c in range(cols):
            x0, x1 = W * c // cols, W * (c + 1) // cols
            y0, y1 = H * r // rows, H * (r + 1) // rows
            ox, oy = round((x1 - x0) * overlap), round((y1 - y0) * overlap)
            x0, x1 = max(0, x0 - ox), min(W, x1 + ox)
            y0, y1 = max(0, y0 - oy), min(H, y1 + oy)
            out.append((f"grid{cols}x{rows}-r{r + 1}c{c + 1}", (x0, y0, x1 - x0, y1 - y0)))
    return out


def half(size, side: str):
    W, H = size
    mid = W // 2
    return (side, (0, 0, mid, H) if side == "left" else (mid, 0, W - mid, H))


def parse_overlap(text: str) -> float:
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*%?\s*", text or "")
    if not m or float(m.group(1)) >= 50:
        raise SystemExit(f"gwt-fetch crop: --overlap wants a percentage under 50, e.g. 10%, got {text!r}")
    return float(m.group(1)) / 100


def pieces(args, size):
    """(name, box in source pixels) for every piece the flags ask for."""
    W, H = size
    if args.from_size and not args.box:
        raise SystemExit("gwt-fetch crop: --from-size goes with --box")
    if parse_overlap(args.overlap) and not args.grid:
        raise SystemExit("gwt-fetch crop: --overlap goes with --grid")
    of_half, frac = getattr(args, "of_half", None), getattr(args, "frac", None)
    if of_half and not frac:
        raise SystemExit("gwt-fetch crop: --of-half goes with --frac")
    if frac:
        fx, fy, fw, fh = parse_frac(frac)
        bx, by, bw, bh = half(size, of_half)[1] if of_half else (0, 0, W, H)
        x0, y0 = bx + round(fx * bw), by + round(fy * bh)
        x1, y1 = min(bx + bw, bx + round((fx + fw) * bw)), min(by + bh, by + round((fy + fh) * bh))
        tag = "-".join(f"{round(v * 1000):03d}" for v in (fx, fy, fw, fh))
        return [(f"{of_half + '-' if of_half else ''}frac-{tag}", (x0, y0, x1 - x0, y1 - y0))]
    if args.box:
        box = parse_box(args.box)
        if args.from_size:
            box = scale_box(box, parse_pair(args.from_size, "--from-size"), size)
        x, y, w, h = box
        if x + w > W or y + h > H:
            raise SystemExit(f"gwt-fetch crop: box {x},{y},{w},{h} reaches past the {W}x{H} image")
        return [(f"box-{x}-{y}-{w}-{h}", box)]
    if args.grid:
        cols, rows = parse_pair(args.grid, "--grid")
        return grid(size, cols, rows, parse_overlap(args.overlap))
    if getattr(args, "halves", False):
        return [half(size, "left"), half(size, "right")]
    return [half(size, args.half)]


EDGE_INK = 0.05  # share of a cut edge that has to be ink for the cut to be called one that may lose text


def edge_warning(image, box) -> list[str]:
    """Which edges of the box are the image's own edges with ink running into them.

    A crop that ends at the edge of the page can end inside the binding: the letters at that edge are cut, and no
    tool can put back what the photo never caught. The warning says so; it never widens the box or invents the
    missing part."""
    from PIL import Image
    x, y, w, h = box
    grey = image.convert("L")
    data = grey.load()
    sides = []
    if x <= 0:
        sides.append(("left", [(0, yy) for yy in range(y, y + h)]))
    if x + w >= grey.width:
        sides.append(("right", [(grey.width - 1, yy) for yy in range(y, y + h)]))
    if y <= 0:
        sides.append(("top", [(xx, 0) for xx in range(x, x + w)]))
    if y + h >= grey.height:
        sides.append(("bottom", [(xx, grey.height - 1) for xx in range(x, x + w)]))
    out = []
    for name, line in sides:
        if not line:
            continue
        dark = sum(1 for point in line if data[point] < 128)
        if dark >= len(line) * EDGE_INK:
            out.append(name)
    return out


def in_root(parent_url: str, box, size) -> str:
    """The URL of box (in a piece of `size` pixels) as one #xywh= fragment on the root image.

    A piece's own row ends in #xywh=X,Y,W,H in the root's pixels; the box is scaled by W,H over
    the piece's real size (it differs after --max) and moved by X,Y.
    """
    x, y, w, h = box
    m = re.search(r"#xywh=(\d+),(\d+),(\d+),(\d+)$", parent_url)
    if not m:
        return f"{parent_url}#xywh={x},{y},{w},{h}"
    X, Y, PW, PH = map(int, m.groups())
    x0, y0, w, h = scale_box(box, size, (PW, PH))
    return f"{parent_url[:m.start()]}#xywh={X + x0},{Y + y0},{w},{h}"


def manifest_rows(folder: Path) -> dict:
    """file -> row of a folder's manifest.tsv, read without creating anything: a dry run must write no folder."""
    path = folder / "manifest.tsv"
    if not path.exists():
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        return {row["file"]: row for row in csv.DictReader(f, delimiter="\t") if row.get("file")}
def record_transform(folder: Path, stem: str, entry: dict) -> Path:
    """What was done to make this piece, beside the pieces: the box, the rotation and the recipe.

    A crop that was read and cited has to be reproducible from the file it came from; the manifest row says where
    the pixels came from, and this says what was done to them."""
    path = folder / TRANSFORMS
    data = {}
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:  # un registro roto no impide cortar: se empieza otro, y el fichero lo dice
            data = {}
    data[stem] = entry
    tmp = folder / f"{TRANSFORMS}.part"
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)
    return path


def _ours(folder: Path) -> bool:
    """True when folder has no manifest.tsv, or one with gwt-fetch's columns."""
    m = folder / "manifest.tsv"
    if not m.exists():
        return True
    with open(m, encoding="utf-8") as f:
        return f.readline().rstrip("\r\n").split("\t") == COLUMNS


RECIPE_KEYS = ("contrast", "flatten", "levels", "scale", "max", "rotate")
TRANSFORMS = "transforms.json"  # the record of every piece cut in a folder
MARKS = "marks.tsv"  # the positions of every piece, and the distances asked for: the table a name is cited by
MARKS_COLUMNS = ("piece", "mark", "kind", "x", "y", "src_x", "src_y", "cell_w", "cell_h", "px", "letters")
BAND = 26  # the strip added under a marked piece for the scale bar: it never covers writing
BARS = (10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000)  # round lengths a scale bar can carry
CITE_BAND = 20  # the least a citation strip adds under a piece: 6 of margin and one line of 14
CITE_LINE = 14  # one line of the citation's own text
CITE_PAD = 6    # the margin above and below it
VIEW_WIDTH = 1300  # the width a reader's viewer shows an image at, at most


def recipe(args) -> dict:
    """How this unit is read: the --recipe file, with any flag given on top."""
    out = {}
    if getattr(args, "recipe", None):
        try:
            out = json.loads(Path(args.recipe).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise SystemExit(f"gwt-fetch crop: --recipe {args.recipe}: {exc}") from None
        if not isinstance(out, dict) or set(out) - set(RECIPE_KEYS):
            raise SystemExit(f"gwt-fetch crop: a recipe holds only {', '.join(RECIPE_KEYS)}")
    out.update({k: getattr(args, k) for k in RECIPE_KEYS if getattr(args, k, None) not in (None, "")})
    try:
        for key in ("contrast", "flatten", "scale"):
            if key in out and not 0 < float(out[key]) <= 100:
                raise ValueError(key)
        for key in ("max", "rotate"):
            if key in out and type(out[key]) is not int:
                raise ValueError(key)
        if out.get("rotate", 180) not in (0, 180) or out.get("max", 1) < 1:
            raise ValueError("rotate is 0 or 180; max is above 0")
        if "levels" in out:
            low, high = (float(p) for p in str(out["levels"]).split(","))
            if not 0 <= low < high <= 100:
                raise ValueError("levels")
    except (TypeError, ValueError) as exc:
        raise SystemExit(f"gwt-fetch crop: bad processing value ({exc}); levels is LOW,HIGH percentiles") from None
    return out


def develop(piece, how):
    """The recipe applied to one piece: flatten the paper, stretch the levels, contrast, enlarge, shrink."""
    from PIL import Image, ImageEnhance, ImageFilter, ImageMath
    if "flatten" in how:  # divide by its own blur: stains and shadows go, ink stays
        gray = piece.convert("L")
        paper = gray.filter(ImageFilter.GaussianBlur(float(how["flatten"])))
        if hasattr(ImageMath, "lambda_eval"):
            piece = ImageMath.lambda_eval(
                lambda a: a["convert"](a["min"](a["g"] * 255 / a["max"](a["p"], 1), 255), "L"), g=gray, p=paper)
        else:
            piece = ImageMath.eval("convert(min(g * 255 / max(p, 1), 255), 'L')", g=gray, p=paper)
    if piece.mode not in ("RGB", "L"):
        piece = piece.convert("RGB")
    if "levels" in how:
        low, high = (float(p) for p in str(how["levels"]).split(","))
        counts = piece.convert("L").histogram()
        total, seen, lo, hi = sum(counts), 0, None, 255
        for value, n in enumerate(counts):
            seen += n
            if lo is None and seen > total * low / 100:
                lo = value
            if seen >= total * high / 100:
                hi = value
                break
        lo = lo or 0
        if hi > lo:
            table = [min(255, max(0, round((v - lo) * 255 / (hi - lo)))) for v in range(256)]
            piece = piece.point(table * len(piece.getbands()))
    if "contrast" in how:
        piece = ImageEnhance.Contrast(piece).enhance(float(how["contrast"]))
    if "scale" in how:
        factor = float(how["scale"])
        piece = piece.resize((round(piece.width * factor), round(piece.height * factor)), Image.LANCZOS)
    if "max" in how and max(piece.size) > how["max"]:
        piece.thumbnail((how["max"], how["max"]), Image.LANCZOS)
    return piece


def piece_bytes(im, box, how, cite=None) -> bytes:
    """The bytes of one piece: the recipe applied to the box of im, saved as the JPEG a row records.

    `replay` cuts a piece again through this same function, so a piece and its replay cannot differ by the
    way each of them was written.
    """
    buf = io.BytesIO()
    x, y, w, h = box
    piece = develop(im.crop((x, y, x + w, y + h)), how)
    if cite is not None:
        piece = cited(piece, citation(x, y, w, h, round(piece.width / w, 2),
                                      (cite or {}).get("cote", ""), (cite or {}).get("ark", "")))
    piece.save(buf, "JPEG", quality=92)
    return buf.getvalue()


def citation(x, y, w, h, k: float, cote: str = "", ark: str = "") -> str:
    """The line a piece carries so it cannot be separated from the page it came from.

    A crop read out of its folder is a picture of some writing somewhere: without the call number, the ark, the box
    and K (how many times the pixels were enlarged) it cannot be cited, and a reader who has to go back for them
    will not. The fields a reader does not have are left out, and the box and K are always there."""
    parts = []
    if cote:
        parts.append(f"cote {cote}")
    if ark:
        parts.append(f"ark {ark}")
    parts.append(f"x,y,w,h {x},{y},{w},{h}")
    parts.append(f"K {k:g}")
    return "  ".join(parts)


def _fit(field: str, room: float, measure) -> str:
    """A field wider than the piece, cut from the front so that what identifies it stays readable.

    An ark printed as a whole URL is wider than a piece 200 px across, and cutting its end is cutting exactly what a
    reader would search for: the `vta...` at the end is the ark. So the front goes, an ellipsis says so, and the tail
    that fits is what is left on the piece."""
    if measure(field) <= room:
        return field
    tail = field
    while tail and measure("…" + tail) > room:
        tail = tail[1:]
    return "…" + tail if tail else "…"


def cite_lines(text: str, width: int) -> list[str]:
    """The citation broken into the lines a piece of this width can hold.

    A piece 200 px wide cannot carry the whole line, and a line that runs off the edge loses its end, which is the
    box and the K: exactly what the citation exists for. So the fields are packed into as many lines as they need,
    measured with the font that draws them, and a field wider than the piece keeps a line to itself rather than
    pushing the rest off the edge."""
    from PIL import Image, ImageDraw
    fields = [f for f in text.split("  ") if f]
    room = max(1, width - 2 * CITE_PAD)
    measure = ImageDraw.Draw(Image.new("RGB", (1, 1))).textlength
    fields = [_fit(field, room, measure) for field in fields]
    lines, current = [], ""
    for field in fields:
        candidate = f"{current}  {field}" if current else field
        if current and measure(candidate) > room:
            lines.append(current)
            current = field
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines or [""]


def cited(piece, text: str):
    """The piece with its citation in a band added under it, never over the writing.

    The band grows with the lines the citation needs: the box and the K are on the piece whatever its width."""
    from PIL import Image, ImageDraw
    W, H = piece.size
    lines = cite_lines(text, W)
    band = CITE_PAD + CITE_LINE * len(lines)
    out = Image.new("RGB", (W, H + band), "white")
    out.paste(piece, (0, 0))  # develop() ya convirtio la pagina: aqui no se toca el modo otra vez
    d = ImageDraw.Draw(out)
    for i, line in enumerate(lines):
        d.text((CITE_PAD, H + CITE_PAD // 2 + i * CITE_LINE), line, fill=(0, 0, 0))
    return out


def marks_of(size, cols: int, rows: int) -> list[dict]:
    """P1..Pn, row by row: the centre of each cell of the piece, and the cell it names.

    The cells are cut the way `grid` cuts them, so a mark and a tile of the same spec name the same patch of the
    page. A mark is a position, not a guess: two readers who cite P3 are looking at the same pixels."""
    W, H = size
    out = []
    for r in range(rows):
        for c in range(cols):
            x0, x1 = W * c // cols, W * (c + 1) // cols
            y0, y1 = H * r // rows, H * (r + 1) // rows
            out.append({"mark": f"P{r * cols + c + 1}", "x": (x0 + x1) // 2, "y": (y0 + y1) // 2,
                        "cell": (x0, y0, x1 - x0, y1 - y0)})
    return out


def bar_length(width: int) -> int:
    """A round number of pixels for the scale bar: the longest one that is still a short bar on this piece."""
    fits = [n for n in BARS if n <= max(40, width // 3)]
    return fits[-1] if fits else BARS[0]


def marked(piece, cols: int, rows: int, cite: str | None = None):
    """The piece with its numbered grid and a pixel scale, ready to be cited by position.

    The grid has to lie over the ink to be a ruler, so it is drawn thin and translucent and each label sits on its
    own small filled box at the corner of its cell; the scale bar goes in a strip added under the piece, where
    there is no writing to cover."""
    from PIL import Image, ImageDraw
    base = piece.convert("RGB")
    W, H = base.size
    grid = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(grid)
    marks = marks_of((W, H), cols, rows)
    for m in marks:
        x0, y0, w, h = m["cell"]
        d.rectangle((x0, y0, x0 + w - 1, y0 + h - 1), outline=(200, 0, 0, 110))
        d.line((m["x"], y0, m["x"], y0 + h - 1), fill=(200, 0, 0, 55))
        d.line((x0, m["y"], x0 + w - 1, m["y"]), fill=(200, 0, 0, 55))
    for m in marks:  # el rotulo va sobre la capa translucida: la tinta de debajo sigue viendose
        x0, y0, w, h = m["cell"]
        d.rectangle((x0, y0, x0 + 5 * len(m["mark"]) + 4, y0 + 11), fill=(255, 244, 140, 170))
        d.text((x0 + 2, y0 + 1), m["mark"], fill=(0, 0, 0, 255))
    ruled = Image.alpha_composite(base.convert("RGBA"), grid).convert("RGB")
    out = Image.new("RGB", (W, H + BAND), "white")
    out.paste(ruled, (0, 0))
    d3 = ImageDraw.Draw(out)
    n = bar_length(W)
    x, y = 6, H + 8
    d3.line((x, y, x + n, y), fill=(0, 0, 0), width=2)
    d3.line((x, y - 4, x, y + 4), fill=(0, 0, 0), width=2)
    d3.line((x + n, y - 4, x + n, y + 4), fill=(0, 0, 0), width=2)
    d3.text((x + n + 6, y - 5), f"{n} px", fill=(0, 0, 0))
    return cited(out, cite) if cite else out


def distance(marks: list[dict], first: str, second: str, letter_height=None) -> dict:
    """The distance between two marks, in pixels, and in letters when the height of a line is given.

    This is the test a reader does by eye ("pierre" has six letters, "nicolas" seven): two marks on the two words
    and the distance between them is a number that can be argued with, and a word too wide for the gap is not the
    word that is written there."""
    by = {m["mark"].upper(): m for m in marks}
    for name in (first, second):
        if name.strip().upper() not in by:
            raise ValueError(f"{name.strip()!r} is not a mark of this piece; there are "
                             f"{', '.join(m['mark'] for m in marks)}")
    a, b = by[first.strip().upper()], by[second.strip().upper()]
    px = math.hypot(b["x"] - a["x"], b["y"] - a["y"])
    row = {"mark": f"{a['mark']}->{b['mark']}", "px": round(px, 1), "letters": None}
    if letter_height:
        height = float(letter_height)
        if height <= 0:
            raise ValueError("--letter-height has to be above 0")
        row["letters"] = round(px / height, 1)
    return row


def write_marks(folder: Path, fresh: list[dict]) -> Path:
    """The marks table of a folder, rewritten whole: the pieces this run touched, and the rows the others left.

    Rewritten and not appended, so a second run over the same pieces leaves the same bytes instead of the same
    marks twice."""
    path = folder / MARKS
    touched = {row["piece"] for row in fresh}
    kept = []
    if path.exists():
        with open(path, newline="", encoding="utf-8") as fh:
            kept = [row for row in csv.DictReader(fh, delimiter="\t") if row.get("piece") not in touched]
    rows = kept + fresh

    def order(row):
        name = row.get("mark") or ""
        return (row.get("piece") or "", row.get("kind") != "mark",
                int(name[1:]) if name[:1] == "P" and name[1:].isdigit() else 0, name)

    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(MARKS_COLUMNS), delimiter="\t", lineterminator="\n")
        w.writeheader()
        for row in sorted(rows, key=order):
            w.writerow({k: row.get(k, "") for k in MARKS_COLUMNS})
    return path


def _mark_one(out: Path, stem: str, im, box, how, cols: int, rows: int, between, letter_height, cite=None):
    """Write the marked copy of one piece and the rows its marks add to the table."""
    from PIL import Image
    x, y, w, h = box
    dev = develop(im.crop((x, y, x + w, y + h)), how)
    marked_path = out / f"{stem}_marks.jpg"
    text = None if cite is None else citation(x, y, w, h, round(dev.width / w, 2),
                                             (cite or {}).get("cote", ""), (cite or {}).get("ark", ""))
    marked(dev, cols, rows, text).save(marked_path, "JPEG", quality=92)
    added = []
    for m in marks_of(dev.size, cols, rows):
        added.append({"piece": stem, "mark": m["mark"], "kind": "mark", "x": m["x"], "y": m["y"],
                     "src_x": x + round(m["x"] * w / dev.width), "src_y": y + round(m["y"] * h / dev.height),
                     "cell_w": m["cell"][2], "cell_h": m["cell"][3]})
    if between:  # ya validado en run(): dos marcas, y solo dos
        first, second = between.split(",")
        try:
            row = distance(marks_of(dev.size, cols, rows), first, second, letter_height)
        except ValueError as exc:
            raise SystemExit(f"gwt-fetch crop: {exc}") from None
        added.append({"piece": stem, "mark": row["mark"], "kind": "distance", "px": row["px"],
                     "letters": "" if row["letters"] is None else row["letters"]})
        print(f"{stem}\t{row['mark']}\t{row['px']} px"
              + (f"\t{row['letters']} letras" if row["letters"] is not None else ""))
    return marked_path, added


def run(args, client=None) -> int:
    try:
        from PIL import Image
    except ImportError:
        print("gwt-fetch crop needs Pillow: pip install 'gramps-web-toolkit[crop]' (or pip install Pillow)",
              file=sys.stderr)
        return 2
    how = recipe(args)
    spec = getattr(args, "marks", None)
    cols = lines = None
    if spec:
        cols, lines = parse_pair(spec, "--marks")
    between, letter_height = getattr(args, "between", None), getattr(args, "letter_height", None)
    if (between or letter_height) and not spec:
        raise SystemExit("gwt-fetch crop: --between and --letter-height go with --marks")
    if between is not None:
        pair = [part.strip() for part in str(between).split(",")]
        if len(pair) != 2 or not all(pair):
            raise SystemExit(f"gwt-fetch crop: --between wants exactly two marks, e.g. P1,P2, got {between!r}")
        between = ",".join(pair)
    cite = None if getattr(args, "no_cite", False) else {"cote": getattr(args, "cote", "") or "",
                                                        "ark": getattr(args, "ark", "") or ""}
    dry = bool(getattr(args, "dry_run", False))
    saved = None if dry else getattr(args, "save_recipe", None)
    if saved:
        try:
            with open(saved, "x", encoding="utf-8") as fh:
                json.dump(how, fh)
        except OSError as exc:
            raise SystemExit(f"gwt-fetch crop: --save-recipe {saved}: {exc}") from None
    view_width = getattr(args, "view_width", None) or VIEW_WIDTH
    min_zoom = getattr(args, "min_zoom", None)
    # what changes the pixels, apart from --max, which the tool always had: it names the piece and its row
    tag = "".join(f"_{k[0]}{how[k]}" for k in RECIPE_KEYS if k != "max" and how.get(k) not in (None, 0))
    tag = tag.replace(",", "-")
    pending: dict = {}  # carpeta de salida -> filas de marcas, escritas una vez al final
    for name in args.images:
        src = Path(name)
        if not src.is_file():
            raise SystemExit(f"gwt-fetch crop: no such file {src}")
        out = Path(args.out) if getattr(args, "out", None) else src.parent
        if not _ours(out):
            raise SystemExit(f"gwt-fetch crop: {out / 'manifest.tsv'} has other columns than gwt-fetch's; "
                             f"write the pieces to another folder with --out DIR")
        row = manifest_rows(src.parent).get(src.name, {}) if _ours(src.parent) else {}
        store = None if dry else Store(out)
        here = src.name if out.resolve() == src.parent.resolve() else os.path.relpath(src, out)
        src_sha = sha256_file(src)
        with Image.open(src) as im:
            im.load()
            turned = how.get("rotate") == 180
            if turned:
                im = im.rotate(180)
            cuts = pieces(args, im.size)
            for cut, (x, y, w, h) in cuts:
                zoom = view_width / w
                if min_zoom and zoom < min_zoom:
                    raise SystemExit(f"gwt-fetch crop: {cut} of {src.name} reaches {zoom:.1f}x, below --min-zoom "
                                     f"{min_zoom}: cut at most {int(view_width / min_zoom)} px wide; nothing cut")
            for cut, (x, y, w, h) in cuts:
                stem = f"{src.stem}_{cut}{tag}"
                label = f"crop {x},{y},{w},{h} of {src.name} sha256:{src_sha}{' ' + tag if tag else ''}"
                box = (im.width - x - w, im.height - y - h, w, h) if turned else (x, y, w, h)  # in the saved file
                url = in_root(row.get("image_url") or here, box, im.size)
                edges = edge_warning(im, box)
                if edges:
                    print(f"gwt-fetch crop: {edges[0]} edge of {src.name} is the edge of the image and ink runs into "
                          f"it: the text there may be cut by the binding, and the box is not widened to guess the "
                          f"rest", file=sys.stderr)
                print(f"aumento {view_width / w:.1f}x (recorte de {w} px a {view_width}): {stem}", file=sys.stderr)
                if dry:
                    wide, tall = develop(im.crop((x, y, x + w, y + h)), how).size
                    print(f"would write {out / (stem + '.jpg')}  {wide}x{tall} px  box {x},{y},{w},{h} of {src.name}")
                    if spec:
                        print(f"would write {out / (stem + '_marks.jpg')} and its {cols * lines} marks")
                    continue
                if store.done(stem, label, url, row.get("manifest_url", "")):
                    if spec:  # a piece cut before this flag existed still gets its ruler
                        _, added = _mark_one(out, stem, im, box, how, cols, lines, between, letter_height, cite)
                        pending.setdefault(out, []).extend(added)
                    continue
                p = store.write(stem, [piece_bytes(im, (x, y, w, h), how, cite)], "image/jpeg", label, url,
                                row.get("manifest_url", ""))
                record_transform(out, stem, {"file": p.name, "source": src.name, "source_sha256": src_sha,
                                             "box": [x, y, w, h], "rotate": how.get("rotate", 0),
                                             "cite": cite,
                                             "recipe": {k: how[k] for k in RECIPE_KEYS if k in how}})
                print(p)
                if spec:
                    _, added = _mark_one(out, stem, im, box, how, cols, lines, between, letter_height, cite)
                    pending.setdefault(out, []).extend(added)
    if spec and not dry:
        for folder, rows in pending.items():  # una escritura por carpeta, no una por imagen
            print(write_marks(folder, rows), file=sys.stderr)
    if dry:
        print(f"dry run: {len(args.images)} image(s) read, nothing written", file=sys.stderr)
    return 0
