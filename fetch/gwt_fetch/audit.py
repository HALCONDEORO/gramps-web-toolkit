"""audit: what a folder of downloaded views holds, before a reader spends a night in it.

A sweep of a register leaves a folder of images, and the questions that come before reading are not about any one
of them: is this page the one two files back, is there a view that belongs to another book, how many are too soft
to read. Each answer is cheap when it is taken over the whole folder and expensive when the reader finds it out
one view at a time.

A repeat here is the same bytes and nothing else. Comparing layout was tried and dropped: a page reduced to a grid
of grey values does not separate two leaves of one register from one leaf photographed twice, because the leaves
share their ruling, their margins and their hand, and the drift of a second scan is as large as the difference
between two pages. Two files with the same sha256 are the same page; two files that only look alike are for the
reader to judge.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from .locate import Unreadable

VIEW = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp")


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
