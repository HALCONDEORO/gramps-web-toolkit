"""calibrate: the floor a book needs, measured once and kept beside the book.

A reader who opens a register learns its hand in the first pages: whether a line stands at 24 pixels or at 15, and
therefore what `doubt` should be asked to judge it against. Today that number is passed by hand on every call
(`--floor 24`), which means it lives in the reader's head and in whatever shell history survived, and two readers
of the same book can judge the same crop by two different floors.

This command keeps that number with the book. One record per book holds the floor, the hand it was measured in and
the sample it came from, in a store the reader names once. `doubt --book` then reads the floor from the record
instead of from the command line, and the verdict says where its floor came from, so a floor that was recorded
months ago is never mistaken for one measured for this crop.

Nothing here reads the network: the sample is a local crop, and the store is a JSON file.
"""
from __future__ import annotations

import json
from pathlib import Path

VERSION = 1  # the store carries it: a floor recorded by an older rule has to be readable as one
COMMANDS = ("calibrate",)  # the subcommand this module adds, named where the parser test can see it
DEFAULT_STORE = "calibracion.json"  # the file `doubt --book` reads when it is not told another


def load(path: str | Path) -> dict:
    """The store, or an empty one. A file that is not a store is refused, not overwritten."""
    try:
        with open(path, encoding="utf-8") as fh:  # skipcq: PTC-W6004
            data = json.load(fh)
    except FileNotFoundError:
        return {"version": VERSION, "books": {}}
    except json.JSONDecodeError as exc:
        raise SystemExit(f"gwt-fetch calibrate: {path} is not a calibration store: {exc}")
    if not isinstance(data, dict) or not isinstance(data.get("books"), dict):
        raise SystemExit(f"gwt-fetch calibrate: {path} is not a calibration store")
    return data


def save(path: str | Path, data: dict) -> None:
    with open(path, "w", encoding="utf-8") as fh:  # skipcq: PTC-W6004
        json.dump(data, fh, ensure_ascii=False, indent=2, sort_keys=True)
        fh.write("\n")


def entry(book: str, floor: float, script: str, source: str, sample: str | None = None,
          measured: dict | None = None, today: str | None = None, first_seen: str | None = None) -> dict:
    """One book's record. `source` says how the floor was come by, because a floor someone typed and a floor
    measured off a line are not the same evidence."""
    from datetime import date
    day = today or date.today().isoformat()
    row = {"book": book, "floor": round(float(floor), 1), "script": script, "source": source,
           "recorded": day, "first_seen": first_seen or day}
    if sample:
        row["sample"] = str(sample)
    if measured:
        row["measured"] = measured
    return row


def record(path: str | Path, book: str, floor: float | None = None, script: str = "humanistic",
           sample: str | None = None, today: str | None = None) -> tuple[dict, dict]:
    """Record one book and answer the store and the entry as it now stands.

    A sample crop sets the floor to the line pitch it measures: a line the reader can read is a line the book's
    floor does not exceed. A crop with no line pitch cannot set one, and says so rather than recording a zero."""
    from . import doubt  # skipcq: PYL-R0401 (doubt asks for the store only when it judges a book)
    if not str(book).strip():
        raise SystemExit("gwt-fetch calibrate: --book takes the book's call number or ark")
    if script not in doubt.SCRIPT_FLOORS:
        raise SystemExit(f"gwt-fetch calibrate: --script takes one of {', '.join(sorted(doubt.SCRIPT_FLOORS))}")
    if (floor is None) == (sample is None):
        raise SystemExit("gwt-fetch calibrate: give one of --floor PX or --from IMG")
    measured = None
    source = "flag"
    if sample is not None:
        if not Path(sample).is_file():
            raise SystemExit(f"gwt-fetch calibrate: no such sample {sample}")
        if not doubt.has_pillow():
            raise SystemExit("gwt-fetch calibrate: measuring a sample needs Pillow "
                             "(pip install 'gramps-web-toolkit[crop]')")
        measured = doubt.measure(Path(sample))
        pitch = measured.get("px_per_line") or 0.0
        if not pitch:
            raise SystemExit("gwt-fetch calibrate: the sample has no line pitch to measure (one or two lines, or "
                             "a blank crop); give a crop of several lines, or the floor with --floor")
        floor = pitch
        source = "sample"
    if floor is None or floor <= 0:
        raise SystemExit("gwt-fetch calibrate: --floor takes pixels per line, more than zero")
    data = load(path)
    book = str(book).strip()
    before = data["books"].get(book) or {}
    row = entry(book, floor, script, source, sample=sample, measured=measured, today=today,
                first_seen=before.get("first_seen"))
    data["version"] = VERSION
    data["books"][book] = row
    return data, row


def floor_for(path: str | Path, book: str) -> tuple[float, str, dict]:
    """The floor and the hand recorded for this book, or a refusal that says how to record them."""
    data = load(path)
    row = data["books"].get(str(book).strip())
    if not row:
        raise SystemExit(f"gwt-fetch doubt: no calibration for {book} in {path}; record it once with "
                         f"`gwt-fetch calibrate --book {book} --from SAMPLE` (or --floor PX)")
    return float(row["floor"]), str(row.get("script") or "humanistic"), row


def table(data: dict) -> list[tuple[str, ...]]:
    """The recorded books as rows, newest record first, for `--list`."""
    cols = ("book", "floor", "script", "source", "first_seen", "recorded")
    rows = []
    for row in data.get("books", {}).values():
        rows.append(tuple(str(row.get(c, "")) for c in cols))
    return sorted(rows, key=lambda r: (r[5], r[0]), reverse=True)


def register(sub) -> tuple[str, ...]:
    """Add this module's subparser and answer the name it registered."""
    s = sub.add_parser("calibrate", help="the floor one book needs, recorded once and read by `doubt --book`",
                       description="Record the pixels per line a book needs, from a sample crop the reader can "
                                   "read (--from) or from a number the reader already knows (--floor), in a store "
                                   "`doubt --book` reads. One record per book; recording it again replaces the "
                                   "floor and keeps the day it was first seen.")
    s.add_argument("--book", required=True, metavar="ID",
                   help="the book's call number or ark: the key `doubt --book` looks up")
    s.add_argument("--floor", type=float, help="pixels per line this book needs, when the reader knows it")
    s.add_argument("--from", dest="sample", metavar="IMG",
                   help="a crop of several lines the reader can read in this book: its line pitch becomes the floor")
    from . import doubt  # skipcq: PYL-R0401 (doubt asks for the store only when it judges a book)
    s.add_argument("--script", choices=sorted(doubt.SCRIPT_FLOORS), default="humanistic",
                   help="the hand the book is written in (default humanistic)")
    s.add_argument("--store", default=DEFAULT_STORE, help=f"the calibration store (default {DEFAULT_STORE})")
    s.add_argument("--list", action="store_true", help="print the recorded books instead of recording one")
    s.add_argument("--json", action="store_true", help="one JSON object on stdout")
    return COMMANDS


def run(args) -> int:
    """The command as the parser hands it over: the listing, or one record."""
    if getattr(args, "list", False):
        data = load(args.store)
        rows = table(data)
        if getattr(args, "json", False):
            print(json.dumps({"version": VERSION, "store": str(args.store), "count": len(rows),
                              "books": data.get("books", {})}, ensure_ascii=False, sort_keys=True))
            return 0
        if not rows:
            print(f"gwt-fetch calibrate: no books recorded in {args.store}")
            return 0
        print("book\tfloor\tscript\tsource\tfirst_seen\trecorded")
        for row in rows:
            print("\t".join(row))
        return 0
    data, row = record(args.store, args.book, floor=args.floor, script=args.script, sample=args.sample)
    save(args.store, data)
    if getattr(args, "json", False):
        print(json.dumps({"version": VERSION, "store": str(args.store), "book": row}, ensure_ascii=False,
                         sort_keys=True))
        return 0
    print(f"gwt-fetch calibrate: {row['book']}  floor {row['floor']:g}  script {row['script']}  "
          f"from {row['source']}  ({args.store})")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Run one record (or the listing) from a command line that already parsed its own arguments."""
    import argparse
    from . import doubt  # skipcq: PYL-R0401 (doubt asks for the store only when it judges a book)
    parser = argparse.ArgumentParser(prog="gwt-fetch calibrate", add_help=False)
    parser.add_argument("--book", required=True)
    parser.add_argument("--floor", type=float)
    parser.add_argument("--from", dest="sample")
    parser.add_argument("--script", default="humanistic", choices=sorted(doubt.SCRIPT_FLOORS))
    parser.add_argument("--store", default=DEFAULT_STORE)
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--json", action="store_true")
    return run(parser.parse_args(argv or []))
