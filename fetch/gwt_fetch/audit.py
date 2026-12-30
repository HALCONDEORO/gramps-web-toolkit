"""audit: what a folder of downloaded views holds, before a reader spends a night in it.

A sweep of a register leaves a folder of images, and the questions that come before reading are not about any one
of them: is this page the one two files back, is there a view that belongs to another book, how many are too soft
to read. Each answer is cheap when it is taken over the whole folder and expensive when the reader finds it out
one view at a time.

`folder-report` is the one line that answers those questions at once, so a sweep is looked at before it is read.

A repeat here is the same bytes and nothing else. Comparing layout was tried and dropped: a page reduced to a grid
of grey values does not separate two leaves of one register from one leaf photographed twice, because the leaves
share their ruling, their margins and their hand, and the drift of a second scan is as large as the difference
between two pages. Two files with the same sha256 are the same page; two files that only look alike are for the
reader to judge.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

from .locate import Unreadable

VIEW = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp")
NUMBERED = re.compile(r"^(\d{4,})_")
REPORT_COLUMNS = ("what", "count", "detail")
DIFF_COLUMNS = ("what", "view", "detail")


def sha(path: Path) -> str:
    """The sha256 of a file, read in one pass: two files with the same sha are the same bytes."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def views(folder: Path):
    """The image files of a folder, by name, in order."""
    if not folder.is_dir():
        raise Unreadable(f"no such folder {folder}")
    return [path for path in sorted(folder.iterdir())
            if path.is_file() and path.suffix.lower() in VIEW and path.stat().st_size > 0]


def duplicates(folder: Path):
    """(view, same_as) for each view whose bytes are those of one already in the folder, in name order."""
    found, seen = [], {}
    for path in views(folder):
        digest = sha(path)
        if digest in seen:
            found.append((path.name, seen[digest]))
            continue
        seen[digest] = path.name
    return found


def skips(numbers):
    """(first, last) for each stretch of view numbers a folder skips, between the first and the last it holds."""
    ordered = sorted(numbers)
    return [(one + 1, two - 1) for one, two in zip(ordered, ordered[1:]) if two - one > 1]


def folder_report(folder: Path):
    """(what, count, detail) for a folder of views, before a reader spends a night in it.

    Five questions, one row each: how many views there are, how many files cannot be opened as an image, which
    view numbers the folder skips, how many pages it repeats, and how many views are too soft or too faint to
    read. A refusal saved as a `.jpg` is a refusal and not a view: it is counted as one that cannot be opened."""
    try:
        from PIL import Image
    except ImportError:
        raise Unreadable("reporting a folder needs Pillow: pip install 'gramps-web-toolkit[crop]'") from None
    from . import quality
    got = views(folder)
    numbers, unreadable = [], []
    for path in got:
        number = NUMBERED.match(path.name)
        if number:
            numbers.append(int(number.group(1)))
        try:
            with Image.open(path) as im:
                im.verify()
        except Exception:  # a saved refusal page, an HTML body, a truncated download
            unreadable.append(path.name)
    others = [path.name for path in sorted(folder.iterdir())
              if path.is_file() and path.suffix.lower() not in VIEW and path.stat().st_size > 0]
    holes = skips(numbers)
    repeats = duplicates(folder)
    flagged = [row["file"] for row in quality.rows(folder)
               if row["flag"] and row["file"] not in unreadable]  # a refusal is not a legibility problem
    rows = [("views", len(got), ""),
            ("refusals", len(unreadable) + len(others), ", ".join(unreadable + others)),
            ("holes", len(holes), ", ".join(f"{first}-{last}" for first, last in holes)),
            ("duplicates", len(repeats), ", ".join(f"{view} = {same_as}" for view, same_as in repeats)),
            ("flagged", len(flagged), ", ".join(flagged))]
    return rows


def run_report(args) -> int:
    """Print the five rows of a folder and exit 1 when the folder has anything a reader would trip over."""
    try:
        rows = folder_report(Path(args.dir))
    except (Unreadable, OSError) as e:
        print(f"gwt-fetch folder-report: {e}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"report": {what: {"count": count, "detail": detail} for what, count, detail in rows}},
                         ensure_ascii=False, indent=1))
    else:
        print("\t".join(REPORT_COLUMNS))
        for row in rows:
            print("\t".join((row[0], str(row[1]), row[2])))
    wrong = [(what, count) for what, count, _detail in rows if what != "views" and count]
    if wrong:
        print("gwt-fetch folder-report: " + "; ".join(f"{count} {what}" for what, count in wrong)
              + ". Each one is a fact about the folder and not about the book", file=sys.stderr)
        return 1
    return 0


def numbered(folder: Path) -> dict:
    """{number: path} for the views of a folder, by the number their name starts with."""
    found = {}
    for path in views(folder):
        got = NUMBERED.match(path.name)
        if got:
            found[int(got.group(1))] = path
    return found


def compare(first: Path, second: Path):
    """(what, view, detail) for what changed between two sweeps of one register.

    `removed` is a view the first pass had and the second does not, `added` the other way round, and `changed`
    a view both hold with different bytes: a second download that came back different is the one thing a
    comparison of names alone never shows."""
    one, two = numbered(first), numbered(second)
    found = []
    for number in sorted(set(one) - set(two)):
        found.append(("removed", one[number].name, "the second pass does not have it"))
    for number in sorted(set(two) - set(one)):
        found.append(("added", two[number].name, "the first pass did not have it"))
    for number in sorted(set(one) & set(two)):
        if sha(one[number]) != sha(two[number]):
            found.append(("changed", two[number].name, f"the bytes differ from the first pass's {one[number].name}"))
    return found


def run_diff(args) -> int:
    """Compare two sweeps of one register and say what changed between them."""
    try:
        changes = compare(Path(args.first), Path(args.second))
    except (Unreadable, OSError) as e:
        print(f"gwt-fetch folder-diff: {e}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"changes": [{"what": w, "view": v, "detail": d} for w, v, d in changes]},
                         ensure_ascii=False, indent=1))
    else:
        print("\t".join(DIFF_COLUMNS))
        for row in changes:
            print("\t".join(row))
    if changes:
        print(f"gwt-fetch folder-diff: {len(changes)} change(s) between the two passes; a view that came back "
              "different is worth opening, a view that only one pass has is worth fetching", file=sys.stderr)
        return 1
    return 0


def run(args) -> int:
    try:
        found = duplicates(Path(args.dir))
    except (Unreadable, OSError) as e:
        print(f"gwt-fetch duplicates: {e}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"duplicates": [{"view": v, "same_as": s} for v, s in found]},
                         ensure_ascii=False, indent=1))
    else:
        print("\t".join(("view", "same_as")))
        for view, same_as in found:
            print("\t".join((view, same_as)))
    if found:
        print(f"gwt-fetch duplicates: {len(found)} view(s) repeat one already in the folder; reading them again "
              "is reading the same page twice", file=sys.stderr)
        return 1
    return 0
