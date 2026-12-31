"""iiif-quality: which quality an Image API is asked for, from what the page itself measures.

A IIIF Image API takes a `quality` segment, and the four it must serve are `native`, `color`, `gray` and
`bitonal`. Asking for `default` is asking the server to decide, and a server decides for the archive, not for the
page: a colour scan of a faint hand comes back with the chroma noise of the paper, a page that is already two tones
comes back as a colour file three times its size, and a page with a stamp comes back with the stamp turned grey.

So the quality is chosen here, from three numbers taken on the saved view: the paper-to-ink distance, the share of
pixels between the two populations, and the share of pixels that carry colour at all. A page with colour of its own
keeps it; a page with faint ink is asked for grey, because the noise that hides a thin stroke sits in the colour
planes and the page has no colour of its own; a page already in two tones is asked for bitonal, which is the same
page with the grain of the scan taken out; anything else is asked for native, which is the file the archive holds,
with nothing done to it.

The choice is a screen and never a reading: the run prints the measurement it was made on and the measurement of
the copy the choice would give, so a page whose quality would make it worse is seen before it is asked for.
Nothing here talks to an archive: it reads the views in a folder and prints the segment to ask for.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from .locate import Unreadable

COLUMNS = ["file", "contrast", "midtones", "colour", "quality", "why", "after"]
QUALITIES = ("native", "color", "gray", "bitonal")  # the four the Image API must serve
FAINT = 0.35  # paper-to-ink distance under which the ink is faint and the colour planes only carry noise
BILEVEL = 0.12  # share of pixels between the two populations under which a page is already two tones
COLOUR = 0.0025  # share of pixels whose channels differ: a stamp, a coloured ink, a tinted paper. A thin
                # ring of red on a 200x200 page is 0.5% of it and 1% was too high to see it: a mark that thin
                # is exactly what a bitonal copy would turn grey


def _numbers(im) -> dict:
    """The three numbers the choice is made on: contrast, midtones and colour, each a share of the page."""
    from .quality import _percentile, contrast_of
    grey = im.convert("L")
    hist = grey.histogram()
    total = sum(hist) or 1
    paper, ink = _percentile(hist, total, 0.95), _percentile(hist, total, 0.05)
    middle = (paper + ink) / 2
    spread = max(1, paper - ink)
    # los medios tonos son lo que queda entre las dos poblaciones, contado sobre una banda alrededor del medio
    band = spread // 4
    midtones = sum(count for level, count in enumerate(hist)
                   if abs(level - middle) <= band) / total
    colour = 0.0
    if im.mode in ("RGB", "RGBA", "P"):
        rgb = im.convert("RGB")
        data = rgb.tobytes()
        different = 0
        for i in range(0, len(data), 3):
            r, g, b = data[i], data[i + 1], data[i + 2]
            if max(r, g, b) - min(r, g, b) > 24:  # un gris tiene los tres canales casi iguales
                different += 1
        colour = different / (len(data) // 3)
    return {"contrast": contrast_of(grey), "midtones": round(midtones, 4), "colour": round(colour, 4)}


def choose(measured: dict) -> tuple[str, str]:
    """The quality to ask for, and why: `native`, `color`, `gray` or `bitonal`, in that order of precedence."""
    if measured["colour"] >= COLOUR:
        return "color", f"{measured['colour']:.1%} of the page carries colour"
    if measured["contrast"] < FAINT:
        return "gray", f"ink at {measured['contrast']:.2f} of the range: the colour planes carry noise, not colour"
    if measured["midtones"] < BILEVEL:
        return "bitonal", f"{measured['midtones']:.1%} of the page between the two tones: it is already two"
    return "native", f"{measured['contrast']:.2f} of contrast and {measured['midtones']:.1%} in midtones"


def after(im, quality: str) -> float:
    """The contrast the page would have once the choice is applied to it, measured on the same page.

    It is what the server would send back, taken here so the choice can be seen before it is asked for: `gray` is
    the page without its colour planes, `bitonal` is the page cut at its own middle, and `native` and `color` are
    the page as it is."""
    from .quality import contrast_of
    grey = im.convert("L")
    if quality == "gray":
        return contrast_of(grey)
    if quality == "bitonal":
        from .quality import _percentile
        hist = grey.histogram()
        total = sum(hist) or 1
        cut = (_percentile(hist, total, 0.95) + _percentile(hist, total, 0.05)) / 2
        return contrast_of(grey.point(lambda level: 255 if level > cut else 0))
    return contrast_of(grey)


def read(path: Path) -> dict:
    """The choice for one saved view: the numbers, the quality, why, and the contrast it would give.

    The copy is read in colour and turned the way a viewer turns it, because the colour a page carries is one of
    the three numbers the choice is made on: the grey copy every other measure uses has already lost it."""
    from .quality import MAX_SIDE, _pillow
    Image, ImageOps = _pillow()
    with Image.open(path) as opened:
        turned = ImageOps.exif_transpose(opened).convert("RGB")
        turned.thumbnail((MAX_SIDE, MAX_SIDE))
        im = turned.copy()
    measured = _numbers(im)
    quality, why = choose(measured)
    return {"file": path.name, "contrast": f"{measured['contrast']:.2f}",
            "midtones": f"{measured['midtones']:.1%}", "colour": f"{measured['colour']:.1%}",
            "quality": quality, "why": why, "after": f"{after(im, quality):.2f}"}


def rows(folder: Path) -> list[dict]:
    from .viewmap import _files
    out = []
    for p in _files(folder):
        try:
            out.append(read(p))
        except Unreadable:
            raise
        except Exception:  # a refusal body or a file that is not an image: nothing to choose on
            out.append({"file": p.name, "contrast": "", "midtones": "", "colour": "", "quality": "",
                        "why": "not an image", "after": ""})
    return out


def run(args, _client) -> int:
    folder = Path(args.folder)
    if not folder.is_dir():
        print(f"gwt-fetch iiif-quality: not a folder: {folder}", file=sys.stderr)
        return 2
    data = rows(folder)
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        print("\t".join(COLUMNS))
        for row in data:
            print("\t".join(row[c] for c in COLUMNS))
    counts = {}
    for row in data:
        if row["quality"]:
            counts[row["quality"]] = counts.get(row["quality"], 0) + 1
    said = ", ".join(f"{n} {q}" for q, n in sorted(counts.items()))
    print(f"gwt-fetch iiif-quality: {len(data)} views: {said or 'nothing to choose on'}", file=sys.stderr)
    return 0 if any(row["quality"] for row in data) else 1


COMMANDS = ("iiif-quality",)


def register(sub) -> tuple[str, ...]:
    """Add this command's subparser and answer the names it registered."""
    s = sub.add_parser("iiif-quality", help="which Image API quality to ask for, from what the page measures",
                       description="Measure each saved view and say which quality to ask its Image API for: "
                                   "`color` when the page carries colour of its own, `gray` when the ink is faint "
                                   "and the colour planes only carry noise, `bitonal` when the page is already two "
                                   "tones, `native` otherwise. The row carries the three numbers it was decided on "
                                   "and the contrast the choice would give. Offline: it reads the folder and asks "
                                   "no archive anything. Exit 0 something chosen, 1 nothing, 2 error. Needs Pillow.")
    s.add_argument("--folder", default=".", help="folder with manifest.tsv and downloaded views")
    s.add_argument("--json", action="store_true", help="one JSON array on stdout")
    return COMMANDS
