"""enhance: bring faded ink back without inventing it, and say when there is nothing to bring back.

A page can be hard to read for reasons that are not the hand: paper that has yellowed, a photograph taken through a
guard, ink that has gone grey. Three clean-ups answer that, and each one is measured before it is kept:

- `normalise` divides the page by a blurred copy of itself, which takes the paper's tone out and leaves the strokes.
- `stretch` spreads the grey levels between the page's own ink and paper, which is what a faded entry needs.
- `threshold` keeps only the ink, with a local mean as the cut, so a shadow across the page does not swallow half
  of it.
- `despeckle` takes the grain and the specks of a microfilm without eating a stroke one pixel wide.

The measure is the same one `quality` uses: paper minus ink over the full grey range, taken on a copy no larger
than `quality`'s own `MAX_SIDE`, so the numbers compare with a `quality` run. A clean-up is kept only when it raises
that number by a margin, on a page that was not readable to begin with, and when it does not the page is left as it
was and the run says "nothing to bring back": a filter that changes a page without making it more readable is a
page that has to be read again. `despeckle` is judged on its own measure, the share of the ink that is grain,
because taking a speck out does not move a percentile and the contrast would say nothing about it.

The copy that is written is the page at the size it was saved in: the measure may be taken on a smaller copy, but the
clean-up is applied to all the pixels there are. A "cleaner" copy at 900 px would lose 77% of a 2000x1400 scan's
pixels and could read worse than the page it replaced.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

COLUMNS = ["file", "measure", "before", "after", "kept", "out"]
CONTRAST_MODES = ("normalise", "stretch", "threshold")
MODES = CONTRAST_MODES + ("despeckle",)
BLUR = 9  # the radius of the copy a page is divided by: wider than a stroke, narrower than a shadow
K = 0.2  # how far below the local mean a pixel has to be to count as ink
MARGIN = 0.05  # how much the contrast has to gain before a clean-up is kept: less than this is noise, not reading
READABLE = 0.55  # a page above this paper-to-ink distance is read as it is: cleaning it changes pixels for nothing
TWO_INK = 60  # the 3x3 mean (255/9 per pixel of ink) below which a pixel has fewer than two ink neighbours
GRAIN = 0.02  # share of the ink that has to be grain before a despeckle has anything to take
GRAIN_LEFT = 0.5  # a despeckle is kept when at most this share of that grain is left


def _load(p: Path):
    """The page in grey, at the size it was saved in: the clean-up is applied to all of it."""
    from PIL import Image
    with Image.open(p) as im:
        return im.convert("L").copy()


def _measure_copy(im):
    """A copy no larger than `quality` reads, so a page's number does not depend on how big the scan is."""
    from .quality import MAX_SIDE
    if max(im.size) <= MAX_SIDE:
        return im
    out = im.copy()
    out.thumbnail((MAX_SIDE, MAX_SIDE))
    return out


def normalise(im):
    """The page divided by a blurred copy of itself: the paper's tone goes, the strokes stay."""
    from PIL import ImageChops, ImageFilter
    background = im.filter(ImageFilter.BoxBlur(BLUR))
    # 255 where the page is as bright as its background, less where the ink is darker
    return ImageChops.difference(im, background).point(lambda v: 255 - min(255, v * 3))


def _percentile(im, share: float) -> int:
    """The grey level below which this share of the page sits, taken from the page's own histogram."""
    hist = im.histogram()
    total = sum(hist) or 1
    target, seen = share * total, 0
    for level, count in enumerate(hist):
        seen += count
        if seen >= target:
            return level
    return 255


def ink_cut(im) -> int:
    """The grey level that separates ink from paper: halfway between the page's own 5th and 95th percentile.

    One black speck or one white scratch does not decide it, and a page photographed through a guard keeps its
    own paper level instead of a fixed cut."""
    return (_percentile(im, 0.05) + _percentile(im, 0.95)) // 2


def _speck_masks(im):
    """The page's ink, and the pixels of it that are grain.

    A pixel of ink with fewer than two ink neighbours is grain, unless it touches the rest of a stroke: that is
    how a stroke ends, and a one-pixel stroke is made of nothing else."""
    from PIL import Image, ImageChops, ImageFilter
    cut = ink_cut(im)
    ink = im.point(lambda v: 255 if v < cut else 0)
    if not ink.histogram()[255]:
        return ink, Image.new("L", im.size, 0)
    neighbours = ink.filter(ImageFilter.BoxBlur(1))  # 255/9 per pixel of ink in the 3x3 window
    thin = ImageChops.multiply(ink, neighbours.point(lambda v: 255 if v < TWO_INK else 0))
    solid = ImageChops.subtract(ink, thin)  # the part of the ink that has neighbours of its own
    near_solid = solid.filter(ImageFilter.BoxBlur(1)).point(lambda v: 255 if v else 0)
    return ink, ImageChops.multiply(thin, ImageChops.invert(near_solid))


def grain(im) -> float:
    """The share of the page's ink that is grain, 0..1: what a despeckle has to take."""
    ink, remove = _speck_masks(im)
    total = ink.histogram()[255]
    if not total:
        return 0.0
    return round(remove.histogram()[255] / total, 4)


def despeckle(im):
    """Grain and specks go and a one-pixel stroke stays, its ends included."""
    from PIL import Image
    _ink, remove = _speck_masks(im)
    if not remove.histogram()[255]:
        return im
    level = _percentile(im, 0.95)  # the page's own paper, not white: a clean page does not gain bright dots
    return Image.composite(im.point(lambda _v: level), im, remove)


def stretch(im):
    """The grey levels spread between the page's own ink and paper."""
    low, high = _percentile(im, 0.02), _percentile(im, 0.98)
    if high <= low:
        return im
    scale = 255 / (high - low)
    return im.point(lambda v: max(0, min(255, int((v - low) * scale))))


def threshold(im):
    """Only the ink, cut against a local mean so a shadow does not swallow half the page."""
    from PIL import ImageChops, ImageFilter
    cut = im.filter(ImageFilter.BoxBlur(BLUR)).point(lambda v: int(v * (1 - K)))
    ink = ImageChops.subtract(cut, im).point(lambda v: 255 if v else 0)
    return ImageChops.invert(ink)


def contrast(im) -> float:
    """Paper minus ink over the full grey range, from the page's own percentiles."""
    from .quality import contrast_of
    return contrast_of(im)


def clean(im, mode: str):
    return {"normalise": normalise, "stretch": stretch, "threshold": threshold, "despeckle": despeckle}[mode](im)


def measure(im, mode: str) -> float:
    """What the mode is judged on: contrast for the three ink clean-ups, the share of grain for a despeckle."""
    return grain(im) if mode == "despeckle" else contrast(im)


def worth_writing(before: float, after: float, mode: str) -> bool:
    """Whether the clean-up is written: it has to measure better, by the mode's own measure."""
    if mode == "despeckle":
        return before >= GRAIN and after <= before * GRAIN_LEFT
    return before < READABLE and after >= before + MARGIN


def run(args, _client) -> int:
    folder = Path(args.folder)
    if not folder.is_dir():
        print(f"gwt-fetch enhance: not a folder: {folder}", file=sys.stderr)
        return 2
    out_dir = Path(args.out) if args.out else folder / "enhanced"
    if out_dir.resolve() == folder.resolve():
        print("gwt-fetch enhance: --out is the folder itself: the copies would land on the originals",
              file=sys.stderr)
        return 1
    from .viewmap import _files
    rows = []
    for p in _files(folder):
        page = _load(p)
        measured = _measure_copy(page)
        before = measure(measured, args.mode)
        after = measure(clean(measured, args.mode), args.mode)
        keep = worth_writing(before, after, args.mode)
        name = f"{p.stem}_{args.mode}.png"
        digits = 4 if args.mode == "despeckle" else 3
        rows.append({"file": p.name, "measure": "grain" if args.mode == "despeckle" else "contrast",
                     "before": f"{before:.{digits}f}", "after": f"{after:.{digits}f}",
                     "kept": "yes" if keep else "no", "out": name if keep else ""})
        if args.apply and keep:
            target = out_dir / name
            if target.exists():
                print(f"gwt-fetch enhance: {target} exists; nothing was written over it", file=sys.stderr)
                return 1
            out_dir.mkdir(parents=True, exist_ok=True)
            clean(page, args.mode).save(target)  # every pixel of the page, not the smaller copy it was measured on
    if args.json:
        print(json.dumps(rows, ensure_ascii=False))
    else:
        print("\t".join(COLUMNS))
        for row in rows:
            print("\t".join(row[c] for c in COLUMNS))
    written = sum(1 for row in rows if row["kept"] == "yes")
    print(f"gwt-fetch enhance: {len(rows)} views, {written} improved by {args.mode}, "
          f"{len(rows) - written} left as they were (nothing to bring back); "
          f"{str(out_dir) if args.apply else 'dry run, nothing written'}", file=sys.stderr)
    return 0
