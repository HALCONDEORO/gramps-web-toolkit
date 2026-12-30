"""folios: a handwritten folio number, read twice and voted.

A folio written by hand in a corner is the one datum a citation cannot get wrong: it places the act in the
book, and a misread digit sends the next reader to another leaf. One pass of an engine over a hand gives a
number with no way to tell whether it is the number. So the same box is read by two page-segmentation modes,
which is two models of one line, and the two readings vote:

- they agree, and the number is read;
- they differ, and the vote is only settled when one of them continues the previous folio, which is the one
  tie-break a page can offer;
- they differ and nothing settles it, and nothing is decided: a folio is not guessed.

A model that read nothing is not a vote in favour of the other one, so that number comes back as a single
reading and says so.
"""
from __future__ import annotations

import csv
import io
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from .crop import parse_box
from .locate import Unreadable

MODES = (7, 13)  # Tesseract's single line, and its raw line: two models of the same number
WHITELIST = "0123456789rv"  # a folio number and, sometimes, the side letter
NUMBER = re.compile(r"(?<!\d)(\d{1,3})\s*([rv])?(?!\d)", re.IGNORECASE)
TOP = 999
COLUMNS = ("value", "how", "first", "second")


def readings(tsv: str) -> list[str]:
    """The folio numbers one reading offers, in the order the engine gave them.

    Only digits, one to three of them, with a side letter when the engine read one: a four-digit year in the
    same box is not a folio, and a reading that offers nothing is not a reading of zero."""
    out = []
    for row in csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE):
        text = (row.get("text") or "").strip()
        for match in NUMBER.finditer(text):
            value = int(match.group(1))
            if not 1 <= value <= TOP:
                continue
            side = (match.group(2) or "").lower()
            out.append(f"{value}{side}")
    return out


def vote(a, b, previous=None):
    """(value, how, first, second) for two readings of one folio number.

    `how` is `agreed`, `continued`, `undecided`, `single` or `none`; only the first two carry a value, and a
    `continued` one is the reading that follows `previous`."""
    first = a[0] if a else None
    second = b[0] if b else None
    if first and second and first == second:
        return first, "agreed", first, second
    if first and second:
        if previous is not None:
            wanted = f"{previous + 1}"
            if first == wanted and second != wanted:
                return first, "continued", first, second
            if second == wanted and first != wanted:
                return second, "continued", first, second
        return None, "undecided", first, second
    if first or second:
        return (first or second), "single", first, second
    return None, "none", None, None


def ocr_line(image: Path, lang: str, box, psm: int) -> str:
    """Tesseract on one box of a view, with a page-segmentation mode of its own and digits only."""
    exe = shutil.which("tesseract")
    if not exe:
        raise Unreadable("tesseract is not installed (apt install tesseract-ocr tesseract-ocr-fra)")
    try:
        from PIL import Image
    except ImportError:
        raise Unreadable("reading a folio number needs Pillow: pip install 'gramps-web-toolkit[crop]'") from None
    x, y, w, h = box
    with Image.open(image) as im:
        if x + w > im.width or y + h > im.height:
            raise Unreadable(f"box reaches past the {im.width}x{im.height} image")
        buf = io.BytesIO()
        im.crop((x, y, x + w, y + h)).save(buf, "PNG")
    done = subprocess.run([exe, "stdin", "stdout", "-l", lang, "--psm", str(psm),
                           "-c", f"tessedit_char_whitelist={WHITELIST}", "tsv"],
                          input=buf.getvalue(), capture_output=True, timeout=300)
    if done.returncode:
        raise Unreadable(done.stderr.decode(errors="replace").strip() or "tesseract failed")
    return done.stdout.decode("utf-8", errors="replace")


def run(args) -> int:
    try:
        if args.tsv_a or args.tsv_b:
            if not (args.tsv_a and args.tsv_b):
                raise ValueError("two readings are two TSVs: give --tsv-a and --tsv-b, or neither")
            first = readings(Path(args.tsv_a).read_text(encoding="utf-8", errors="replace"))
            second = readings(Path(args.tsv_b).read_text(encoding="utf-8", errors="replace"))
        else:
            image = Path(args.image)
            if not image.is_file():
                raise Unreadable(f"no such file {image}")
            if not args.box:
                raise ValueError("--box x,y,w,h says where the number stands on the view")
            box = parse_box(args.box)
            first = readings(ocr_line(image, args.lang, box, MODES[0]))
            second = readings(ocr_line(image, args.lang, box, MODES[1]))
    except (Unreadable, ValueError, OSError) as e:
        print(f"gwt-fetch folio-number: {e}", file=sys.stderr)
        return 2
    value, how, a, b = vote(first, second, args.previous)
    if args.json:
        print(json.dumps({"value": value, "how": how, "first": a, "second": b,
                          "previous": args.previous}, ensure_ascii=False, indent=1))
    else:
        print("\t".join(COLUMNS))
        print("\t".join((value or "", how, a or "", b or "")))
    if how == "undecided":
        print(f"gwt-fetch folio-number: the two models read {a} and {b}: no tie-break, and a folio number is "
              "not guessed", file=sys.stderr)
        return 1
    if how == "single":
        print(f"gwt-fetch folio-number: only one model read a number ({a or b}): a single reading, not a vote",
              file=sys.stderr)
    if how == "none":
        print("gwt-fetch folio-number: neither model read a folio number in the box; that is not proof the "
              "leaf carries none", file=sys.stderr)
        return 1
    return 0
