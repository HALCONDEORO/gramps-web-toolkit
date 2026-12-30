"""enhance: bring faded ink back without inventing it, and say when there is nothing to bring back.

A page can be hard to read for reasons that are not the hand: paper that has yellowed, a photograph taken through a
guard, ink that has gone grey. Three clean-ups answer that, and each one is measured before it is kept:

- `normalise` divides the page by a blurred copy of itself, which takes the paper's tone out and leaves the strokes.
- `stretch` spreads the grey levels between the page's own ink and paper, which is what a faded entry needs.
- `threshold` keeps only the ink, with a local mean as the cut, so a shadow across the page does not swallow half
  of it.

The measure is the same one `quality` uses: paper minus ink over the full grey range, taken on a copy no larger
than `quality`'s own `MAX_SIDE`, so the numbers compare with a `quality` run. A clean-up is kept only when it raises
that number by a margin, on a page that was not readable to begin with, and when it does not the page is left as it
was and the run says "nothing to bring back": a filter that changes a page without making it more readable is a
page that has to be read again.

The copy that is written is the page at the size it was saved in: the measure may be taken on a smaller copy, but the
clean-up is applied to all the pixels there are. A "cleaner" copy at 900 px would lose 77% of a 2000x1400 scan's
pixels and could read worse than the page it replaced.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

COLUMNS = ["file", "before", "after", "kept", "out"]
MODES = ("normalise", "stretch", "threshold", "debleed")
BLUR = 9  # the radius of the copy a page is divided by: wider than a stroke, narrower than a shadow
K = 0.2  # how far below the local mean a pixel has to be to count as ink
MARGIN = 0.05  # how much the contrast has to gain before a clean-up is kept: less than this is noise, not reading
READABLE = 0.55  # a page above this paper-to-ink distance is read as it is: cleaning it changes pixels for nothing
BLEED = 25  # grey levels below the paper that a mark has to pass to be a hand and not the other face
BLEED_SHARE = 0.005  # share of the page that has to be bleed before there is anything to take away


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


def _percentile(im, share: float) -> int:
    """The grey level below which this share of the page sits, from the page's own histogram."""
    hist = im.histogram()
    total = sum(hist) or 1
    target, seen = share * total, 0
    for level, count in enumerate(hist):
        seen += count
        if seen >= target:
            return level
    return 255


def normalise(im):
    """The page divided by a blurred copy of itself: the paper's tone goes, the strokes stay."""
    from PIL import ImageChops, ImageFilter
    background = im.filter(ImageFilter.BoxBlur(BLUR))
    # 255 where the page is as bright as its background, less where the ink is darker
    return ImageChops.difference(im, background).point(lambda v: 255 - min(255, v * 3))


def stretch(im):
    """The grey levels spread between the page's own ink and paper."""
    hist = im.histogram()
    total = sum(hist) or 1

    def percentile(share: float) -> int:
        target, seen = share * total, 0
        for level, count in enumerate(hist):
            seen += count
            if seen >= target:
                return level
        return 255

    low, high = percentile(0.02), percentile(0.98)
    if high <= low:
        return im
    scale = 255 / (high - low)
    return im.point(lambda v: max(0, min(255, int((v - low) * scale))))


def debleed(im):
    """The marks that came through the sheet are paper again, and the hand that wrote the page stays.

    Ink on the back shows through as a layer only a few grey levels below the paper, far lighter than any hand
    that wrote on the front. So everything within `BLEED` grey levels of the page's own paper is flattened to that
    paper and the rest is left exactly as it is: the paper is the page's, not white, and a faint act, which is
    darker than the bleed, survives the cut."""
    from PIL import Image
    if im.mode != "L":
        im = im.convert("L")  # una imagen en color no tiene un nivel de papel: se mide y se corta en gris
    paper = _percentile(im, 0.95)
    cut = paper - BLEED
    return im.point(lambda v: paper if v > cut else v)


def bleed_share(im) -> float:
    """The share of the page that sits between the paper and the cut: what came through the sheet, 0..1."""
    paper = _percentile(im, 0.95)
    cut = paper - BLEED
    marks = im.point(lambda v: 255 if cut < v < paper else 0)
    total = im.width * im.height
    return round(marks.histogram()[255] / total, 4) if total else 0.0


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
    return {"normalise": normalise, "stretch": stretch, "threshold": threshold, "debleed": debleed}[mode](im)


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
        if args.mode == "debleed":  # se juzga por lo que quita, no por el contraste: la pagina ya se leia
            before = bleed_share(measured)
            after = bleed_share(debleed(measured))
            keep = before >= BLEED_SHARE and after <= before / 2
        else:
            before = contrast(measured)
            after = contrast(clean(measured, args.mode))
            keep = before < READABLE and after >= before + MARGIN
        name = f"{p.stem}_{args.mode}.png"
        digits = 4 if args.mode == "debleed" else 3
        rows.append({"file": p.name, "before": f"{before:.{digits}f}", "after": f"{after:.{digits}f}",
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
    kept = sum(1 for row in rows if row["kept"] == "yes")
    print(f"gwt-fetch enhance: {len(rows)} views, {kept} improved by {args.mode}, "
          f"{len(rows) - kept} left as they were (nothing to bring back); "
          f"{str(out_dir) if args.apply else 'dry run, nothing written'}", file=sys.stderr)
    return 0
