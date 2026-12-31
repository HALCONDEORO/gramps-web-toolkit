"""cache: what the toolkit keeps of an archive's answers, and how to let it go.

A session asks the same archive for the same manifest and the same info.json once per view, so the toolkit keeps
each answer on disk with the ETag the server gave it: a later run asks with `If-None-Match`, or asks nothing while
the copy is fresh. That is what makes a book cheap to sweep twice, and it is also a folder that grows for as long as
the toolkit is used: forty answers for a book, a few hundred for a series, and nothing ever leaves.

This says what the folder holds and takes out what is no longer worth keeping. An answer older than the age the run
gives goes, because a manifest that has not been asked about in a month is a manifest nobody is reading, and the
next run that needs it will fetch it again in one request. A copy that does not parse goes too: it is a half write
or a hand edit, and it is not an answer. `--dry-run` names what would go and deletes nothing, which is how a folder
is measured before it is emptied.

Nothing here talks to an archive: it reads the cache folder and deletes files in it, and that is all.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from .tile_cache import Cache

COLUMNS = ["folder", "copies", "bytes", "oldest_days", "removed", "kept", "unreadable", "bytes_freed"]
DAY = 86400.0  # a cache age is given in days and kept in seconds


def stats(folder: Path, cache: Cache | None = None) -> dict:
    """What the folder holds: how many copies, how many bytes, and how old the oldest one is."""
    cache = cache or Cache(folder)
    copies = total = 0
    oldest = 0.0
    now = cache.clock()
    for path, entry in cache.entries():
        copies += 1
        try:
            total += path.stat().st_size
        except OSError:
            pass
        if entry is None:
            continue
        try:
            age = now - float(entry.get("fetched_at", 0))
        except (TypeError, ValueError):
            continue
        oldest = max(oldest, age / DAY)
    return {"folder": str(folder), "copies": copies, "bytes": total, "oldest_days": round(oldest, 1)}


def run(args, _client) -> int:
    folder = Path(args.folder)
    if not folder.is_dir():
        print(f"gwt-fetch cache: not a folder: {folder}", file=sys.stderr)
        return 2
    cache = Cache(folder)
    if args.older_than is None:
        got = stats(folder, cache)
        row = {"folder": got["folder"], "copies": str(got["copies"]), "bytes": str(got["bytes"]),
               "oldest_days": f"{got['oldest_days']:.1f}", "removed": "", "kept": "", "unreadable": "",
               "bytes_freed": ""}
        if args.json:
            print(json.dumps([row], ensure_ascii=False))
        else:
            print("\t".join(COLUMNS))
            print("\t".join(row[c] for c in COLUMNS))
        print(f"gwt-fetch cache: {got['copies']} copies, {got['bytes']} bytes, oldest {got['oldest_days']:.1f} days",
              file=sys.stderr)
        return 0 if got["copies"] else 1
    if args.older_than < 0:
        print("gwt-fetch cache: --older-than is a number of days, 0 or more", file=sys.stderr)
        return 2
    got = cache.purge(args.older_than * DAY, dry_run=args.dry_run)
    row = {"folder": str(folder), "copies": "", "bytes": "", "oldest_days": "",
           "removed": str(len(got["removed"])), "kept": str(got["kept"]), "unreadable": str(got["unreadable"]),
           "bytes_freed": str(got["bytes"])}
    if args.json:
        print(json.dumps([dict(row, files=got["removed"])], ensure_ascii=False))
    else:
        print("\t".join(COLUMNS))
        print("\t".join(row[c] for c in COLUMNS))
    what = "would go" if args.dry_run else "gone"
    print(f"gwt-fetch cache: {len(got['removed'])} copies {what} ({got['bytes']} bytes), {got['kept']} kept, "
          f"{got['unreadable']} unreadable", file=sys.stderr)
    return 0 if got["removed"] else 1


COMMANDS = ("cache",)


def register(sub) -> tuple[str, ...]:
    """Add this command's subparser and answer the names it registered."""
    s = sub.add_parser("cache", help="what the toolkit keeps of an archive's answers, and how to let it go",
                       description="Read the cache folder the toolkit keeps manifests and info.json files in: "
                                   "without --older-than it says how many copies it holds and how old the oldest "
                                   "is; with it, it deletes the copies older than that many days, and the ones "
                                   "that do not parse, and says what went. --dry-run names them and deletes "
                                   "nothing. Exit 0 something was found or removed, 1 nothing, 2 error. Offline.")
    s.add_argument("--folder", required=True, help="the cache folder the toolkit was pointed at")
    s.add_argument("--older-than", type=float, metavar="DAYS",
                   help="delete the copies whose last answer is older than this many days")
    s.add_argument("--dry-run", action="store_true", help="with --older-than: name the copies and delete nothing")
    s.add_argument("--json", action="store_true", help="one JSON array on stdout")
    return COMMANDS
