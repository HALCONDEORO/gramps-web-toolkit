"""doubt: whether a crop can be read at all, with the measurement that says so.

A reader who calls an act doubtful is making a claim about a picture. This command turns that claim into numbers
and a closed set of reasons, so the same crop gets the same answer from any reader, and so a lane can say *why* it
left a field open instead of saying it felt difficult.

The verdict is about one crop, not one act: the reading unit is the crop, and a page can be legible everywhere
except the corner where the surname is. What is measured is what `quality` already measures, on the same copy of
the file, so the two commands never disagree about the same pixels.

A crop below the floor of its script is `doubtful`, and below three quarters of it `illegible`: the first asks for
a second reading, the second asks for the view to be fetched again rather than read harder. With `--as-doubtful`
the reader may still have the numbers when it is below the floor, and the verdict says it was declared.

The command reads local files and nothing else.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import quality

VERSION = 1  # the verdict carries it: thresholds change, and an old verdict has to be readable as one
COMMANDS = ("doubt",)  # the subcommand this module adds, named where the parser test can see it

LEGIBLE, DOUBTFUL, ILLEGIBLE = "legible", "doubtful", "illegible"
STATES = (LEGIBLE, DOUBTFUL, ILLEGIBLE)

# The reasons a crop cannot be read, and nothing outside this list: a count by reason only means something if the
# words are fixed. `tilt` is here because a page off level does not give a line pitch to trust, and `empty` because
# a plate the viewer served is not a page that failed.
REASONS = ("blur", "faint", "tilt", "fold", "bleed", "crop-edge", "stain", "empty", "hand-change", "wrong-page",
           "unmeasured")  # a crop of one or two lines has no line pitch, and that is not a fault

# Pixels per line a script needs before a reading can be asked of it. A humanistic hand is read from wider
# strokes than a procesal one, and a printed form has its own layout: one floor for all three would either refuse
# readable pages or bless unreadable ones.
SCRIPT_FLOORS = {"humanistic": 18.0, "procesal": 22.0, "printed": 14.0}
ILLEGIBLE_SHARE = 0.75  # below this share of the floor the crop is not doubtful, it is unreadable
EXIT = {LEGIBLE: 0, DOUBTFUL: 1, ILLEGIBLE: 3}


def measure(p: Path) -> dict:
    """What `quality` measures about this crop, taken once and carried in the verdict.

    A pitch of zero has two very different causes and the verdict must not confuse them: a crop of one or two
    lines has no pitch to measure, and that is the normal case for a surname; a file that cannot be opened has
    no measurement at all. `pitch_reason` says which."""
    image = _opened(p)  # refuses a file that is not an image before anything is measured
    pitch = quality.px_per_line(p)
    contrast = _contrast(image)
    return {"px_per_line": pitch, "ink_contrast": round(contrast, 4),
            "sharpness": round(quality.sharpness(p), 1), "skew": quality.skew(p),
            "ink_share": round(quality.ink_share_of(image), 5),
            "pitch_reason": "measured" if pitch else "no_lines"}


def has_pillow() -> bool:
    try:
        import PIL  # noqa: F401
    except Exception:
        return False
    return True


def _opened(p: Path):
    """The crop as one greyscale image, or a refusal that says the file is not one."""
    from PIL import Image, UnidentifiedImageError
    try:
        with Image.open(p) as im:
            return im.convert("L").copy()
    except UnidentifiedImageError:
        raise SystemExit(f"gwt-fetch doubt: not an image this can read: {p}")


PAPER_SHARE = 0.99  # the brightest 1% of a crop is its paper
INK_SHARE = 0.01  # and the darkest 1% is its ink


def _contrast(image) -> float:
    """Paper minus ink over the full grey range, from the crop's own extremes.

    `quality` measures a page with the 95th and 5th percentiles, which is right for a page: there is plenty of
    paper and plenty of ink. A crop is not a page. A surname on white is 98% paper, and the 5th percentile is
    still paper, so black ink on white comes out as a contrast of zero; the same crop cut to its own ink is
    almost all ink, and the 95th percentile is ink, so it comes out at zero again. The 1% extremes survive both
    ends, which is what a crop needs."""
    histogram = image.histogram()
    total = sum(histogram)
    if not total:
        return 0.0
    paper = quality._percentile(histogram, total, PAPER_SHARE)  # skipcq: PYL-W0212
    ink = quality._percentile(histogram, total, INK_SHARE)  # skipcq: PYL-W0212
    return max(0.0, (paper - ink) / 255.0)


def _flags(measured: dict, target: float) -> dict:
    """What the numbers say about this crop, each flag named once so the state and the reasons agree."""
    pitch = measured.get("px_per_line") or 0.0
    contrast = measured.get("ink_contrast", 1.0)
    has_pitch = pitch > 0
    return {"pitch": pitch, "has_pitch": has_pitch, "contrast": contrast,
            "soft": measured.get("sharpness", 0.0) < quality.BLUR_THRESHOLD,
            "faint": contrast < quality.CONTRAST_THRESHOLD,
            # A tilt is read off the rows of ink: with no rows there is nothing to be off level, and a crop of
            # one line would otherwise be called tilted on a number that means nothing.
            "tilt": has_pitch and abs(measured.get("skew", 0.0)) >= quality.SKEW_PITCH_MAX,
            "short": has_pitch and pitch < target}


def _reasons(flags: dict) -> list[str]:
    """The reasons a reader acts on, from a closed list: fetch again sharper, stretch, or re-measure the page."""
    out = [reason for reason, present in (("blur", flags["soft"]), ("faint", flags["faint"]),
                                          ("tilt", flags["tilt"])) if present]
    if not flags["has_pitch"]:
        out.append("unmeasured")
    return out


def _state(flags: dict, target: float) -> str:
    """The state of the crop: below three quarters of the floor it is unreadable, below the floor doubtful."""
    if flags["faint"] and quality.illegible([flags["contrast"]], quality.CONTRAST_THRESHOLD):
        return ILLEGIBLE
    if flags["has_pitch"] and flags["pitch"] < target * ILLEGIBLE_SHARE:
        return ILLEGIBLE
    if flags["short"] or flags["soft"] or flags["faint"] or flags["tilt"]:
        return DOUBTFUL
    return LEGIBLE


def _answer(measured: dict, script: str, target: float, floor_source: str, book: str | None, declared: bool,
            state: str, reasons: list[str]) -> dict:
    """The verdict as one object: the state, its reasons and the numbers and origins behind both."""
    return {"version": VERSION, "state": state, "reasons": sorted(set(reasons)), "script": script,
            "floor": target, "floor_source": floor_source, "book": book, "declared": bool(declared),
            "measurements": measured}


def verdict(measured: dict, script: str = "humanistic", floor: float | None = None,
            declared: bool = False, floor_source: str = "script", book: str | None = None) -> dict:
    """The state of a crop, the reasons behind it, and the numbers it was judged on.

    The reasons are gathered before the state, because they are what the reader acts on: `blur` means fetch the
    view again sharper, `faint` means the ink has gone and a stretch may help, `tilt` means the pitch is not a
    measurement. An empty crop is named empty and nothing else, because a plate has no stroke to be soft about."""
    target = floor if floor is not None else SCRIPT_FLOORS.get(script, SCRIPT_FLOORS["humanistic"])
    ink_share = measured.get("ink_share")
    if ink_share is not None and ink_share < quality.INK_SHARE_FLOOR:
        return _answer(measured, script, target, floor_source, book, declared, ILLEGIBLE, ["empty"])
    flags = _flags(measured, target)
    return _answer(measured, script, target, floor_source, book, declared, _state(flags, target),
                   _reasons(flags))


def _resolve_floor(script: str | None, floor: float | None, book: str | None,
                   calibration: str | None) -> tuple[float | None, str | None, str]:
    """The floor, the hand and where they came from: a typed floor beats the book, the book beats the script.

    A hand typed next to a book is refused rather than mixed in, because the book's floor was measured in the
    hand the record carries: judging that floor in another hand joins two rules and the answer stops meaning one
    thing."""
    from . import floorstore
    if floor is not None:
        return floor, script, "flag"
    if not book:
        return None, script, "script"
    recorded, recorded_script, _row = floorstore.floor_for(calibration or floorstore.DEFAULT_STORE, book)
    if script and script != recorded_script:
        raise SystemExit(f"gwt-fetch doubt: --script {script} contradicts the hand recorded for {book} "
                         f"({recorded_script}): the floor was measured in that hand, and judging in another "
                         f"one mixes two rules. Drop --script, or calibrate the book again with "
                         f"`gwt-fetch calibrate --book {book} --script {script}`")
    return recorded, recorded_script, "book"


def _crop(p: Path, box: str | None) -> Path:
    """The crop to judge: the file itself, or the box cut out of it and written beside it."""
    if not box:
        return Path(p)
    try:
        x, y, w, h = [int(one) for one in box.replace(" ", "").split(",")]
    except ValueError:
        raise SystemExit("gwt-fetch doubt: --box takes x,y,w,h in pixels")
    from PIL import Image
    crop = Path(p).with_name(Path(p).stem + f"_box-{x}-{y}-{w}-{h}" + Path(p).suffix)
    with Image.open(p) as im:
        if x < 0 or y < 0 or x + w > im.width or y + h > im.height:
            raise SystemExit(f"gwt-fetch doubt: the box {box} does not fit in {im.width}x{im.height}")
        im.crop((x, y, x + w, y + h)).save(crop)
    return crop


def judge(p: Path, script: str | None = None, floor: float | None = None, box: str | None = None,
          declared: bool = False, book: str | None = None, calibration: str | None = None) -> dict:
    """The verdict for one crop, with the box it was cut from when the caller says which box that was.

    A floor typed on the command line beats the book's record, because the reader who types one has the crop in
    front of them; a book's record beats the floor of the script, because a book was measured and a script is a
    default. Which of the three answered is carried in the verdict, so an old record is never read as a fresh
    measurement."""
    if not Path(p).is_file():
        raise SystemExit(f"gwt-fetch doubt: no such file {p}")
    if not has_pillow():
        raise SystemExit("gwt-fetch doubt: reading an image needs Pillow (pip install 'gramps-web-toolkit[crop]')")
    floor, script, floor_source = _resolve_floor(script, floor, book, calibration)
    crop = _crop(Path(p), box)
    answer = verdict(measure(crop), script=script or "humanistic", floor=floor, declared=declared,
                     floor_source=floor_source, book=book)
    answer["crop"] = {"path": str(crop), "box": box or None, "from": str(p)}
    return answer


def register(sub) -> tuple[str, ...]:
    """Add this module's subparser and answer the name it registered."""
    s = sub.add_parser("doubt", help="whether a crop can be read, with the measurement and the reason",
                       description="Judge one crop: LEGIBLE, DUDOSO or ILEGIBLE, with the pixels per line against "
                                   "the floor of its script, the ink contrast and the sharpness behind the answer, "
                                   "and the reason from a closed list. Exit 0 legible, 1 doubtful, 3 illegible, "
                                   "2 error.")
    s.add_argument("image", metavar="IMG", help="the crop to judge, or the view when --box says which part")
    s.add_argument("--script", choices=sorted(SCRIPT_FLOORS),
                   help="the hand the crop is written in, which sets the floor (default humanistic, or the hand "
                        "recorded for --book)")
    s.add_argument("--floor", type=float,
                   help="pixels per line this crop needs, over the floor of its script")
    s.add_argument("--book", metavar="ID",
                   help="the book this crop belongs to: its recorded floor is used when --floor is not given "
                        "(`gwt-fetch calibrate --book ID`)")
    s.add_argument("--calibration", metavar="PATH",
                   help="the calibration store `--book` reads (default calibracion.json)")
    s.add_argument("--box", help="x,y,w,h: cut this box first and judge the crop, not the whole view")
    s.add_argument("--as-doubtful", action="store_true",
                   help="give the numbers even when the crop is below the floor, marked as declared")
    s.add_argument("--json", action="store_true", help="one JSON object on stdout")
    return COMMANDS


def main(argv: list[str] | None = None) -> int:
    """Run one verdict from a command line that already parsed its own arguments."""
    import argparse
    parser = argparse.ArgumentParser(prog="gwt-fetch doubt", add_help=False)
    parser.add_argument("image")
    parser.add_argument("--script", default=None, choices=sorted(SCRIPT_FLOORS))
    parser.add_argument("--floor", type=float)
    parser.add_argument("--book")
    parser.add_argument("--calibration")
    parser.add_argument("--box")
    parser.add_argument("--as-doubtful", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv or [])
    answer = judge(Path(args.image), script=args.script, floor=args.floor, box=args.box,
                   declared=args.as_doubtful, book=args.book, calibration=args.calibration)
    if args.json:
        print(json.dumps(answer, ensure_ascii=False))
    else:
        measured = answer["measurements"]
        print(f"{answer['state'].upper()}  {answer['crop']['path']}  script {answer['script']}  "
              f"floor {answer['floor']:g} ({answer['floor_source']})  "
              + (f"book {answer['book']}  " if answer.get('book') else "")
              + f"px_per_line {measured['px_per_line']:g}  "
              f"contrast {measured['ink_contrast']:g}  sharpness {measured['sharpness']:g}  "
              f"skew {measured['skew']:g}  reasons {','.join(answer['reasons']) or '-'}")
    return EXIT.get(answer["state"], 2)
