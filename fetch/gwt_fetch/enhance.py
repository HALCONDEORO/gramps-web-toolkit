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
MODES = ("normalise", "stretch", "threshold")
BLUR = 9  # the radius of the copy a page is divided by: wider than a stroke, narrower than a shadow
K = 0.2  # how far below the local mean a pixel has to be to count as ink
MARGIN = 0.05  # how much the contrast has to gain before a clean-up is kept: less than this is noise, not reading
READABLE = 0.55  # a page above this paper-to-ink distance is read as it is: cleaning it changes pixels for nothing
PARAMETERS = {  # what a preset may set: the numbers a series learns from the pages that read well there
    "blur": (1, 51), "k": (0.01, 1.0), "margin": (0.0, 1.0), "readable": (0.0, 1.0)}


def read_presets(path: Path) -> dict:
    """The named presets a data file holds, checked before a single page is measured.

    A preset is data, not code: a series that reads well with a wider blur or a gentler cut repeats it by naming
    the file and the preset instead of editing the tool. Everything a preset cannot set is refused by name, so a
    typo is a refusal and not a silent default."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError(f"no such preset file: {path}")
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path} is not JSON: {exc}")
    if not isinstance(data, dict) or not data:
        raise ValueError(f"{path} holds no presets: want an object of name to parameters")
    out = {}
    for name, params in data.items():
        if not isinstance(params, dict):
            raise ValueError(f"{path}: preset {name!r} is not an object of parameters")
        unknown = sorted(set(params) - set(PARAMETERS))
        if unknown:
            raise ValueError(f"{path}: preset {name!r} sets {', '.join(unknown)}; "
                             f"a preset may set {', '.join(sorted(PARAMETERS))}")
        for key, value in params.items():
            low, high = PARAMETERS[key]
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not low <= value <= high:
                raise ValueError(f"{path}: preset {name!r} sets {key} to {value!r}; want a number between "
                                 f"{low:g} and {high:g}")
        out[name] = dict(params)
    return out


def choose_preset(presets: dict, name: str | None) -> dict:
    """The preset asked for by name, or the only one there is: an ambiguous file is refused, not guessed."""
    if name is None:
        if len(presets) == 1:
            return next(iter(presets.values()))
        raise ValueError(f"the preset file holds {len(presets)} presets ({', '.join(sorted(presets))}): "
                         f"name one with --preset-name")
    if name not in presets:
        raise ValueError(f"no preset named {name!r}: the file holds {', '.join(sorted(presets))}")
    return presets[name]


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


def normalise(im, blur: int = BLUR):
    """The page divided by a blurred copy of itself: the paper's tone goes, the strokes stay."""
    from PIL import ImageChops, ImageFilter
    background = im.filter(ImageFilter.BoxBlur(blur))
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


def threshold(im, blur: int = BLUR, k: float = K):
    """Only the ink, cut against a local mean so a shadow does not swallow half the page."""
    from PIL import ImageChops, ImageFilter
    cut = im.filter(ImageFilter.BoxBlur(blur)).point(lambda v: int(v * (1 - k)))
    ink = ImageChops.subtract(cut, im).point(lambda v: 255 if v else 0)
    return ImageChops.invert(ink)


def contrast(im) -> float:
    """Paper minus ink over the full grey range, from the page's own percentiles."""
    from .quality import contrast_of
    return contrast_of(im)


def clean(im, mode: str, preset: dict | None = None):
    """The clean-up of that name, with the numbers the run's preset gives it where it has them."""
    preset = preset or {}
    blur = int(preset.get("blur", BLUR))
    if mode == "normalise":
        return normalise(im, blur)
    if mode == "threshold":
        return threshold(im, blur, float(preset.get("k", K)))
    return {"stretch": stretch}[mode](im)


def run(args, _client) -> int:
    folder = Path(args.folder)
    if not folder.is_dir():
        print(f"gwt-fetch enhance: not a folder: {folder}", file=sys.stderr)
        return 2
    preset = {}
    if getattr(args, "preset", None):
        try:
            preset = choose_preset(read_presets(Path(args.preset)), getattr(args, "preset_name", None))
        except ValueError as exc:
            print(f"gwt-fetch enhance: {exc}", file=sys.stderr)
            return 2
    margin = float(preset.get("margin", MARGIN))
    readable = float(preset.get("readable", READABLE))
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
        before = contrast(measured)
        after = contrast(clean(measured, args.mode, preset))
        keep = before < readable and after >= before + margin
        name = f"{p.stem}_{args.mode}.png"
        rows.append({"file": p.name, "before": f"{before:.3f}", "after": f"{after:.3f}",
                     "kept": "yes" if keep else "no", "out": name if keep else ""})
        if args.apply and keep:
            target = out_dir / name
            if target.exists():
                print(f"gwt-fetch enhance: {target} exists; nothing was written over it", file=sys.stderr)
                return 1
            out_dir.mkdir(parents=True, exist_ok=True)
            clean(page, args.mode, preset).save(target)  # every pixel of the page, not the smaller copy it was measured on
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
