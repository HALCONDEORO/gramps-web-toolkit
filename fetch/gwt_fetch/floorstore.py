"""floorstore: the calibration store itself, so that `doubt` can read a book's floor without importing the
command that writes it.

The store is one JSON file: a version and one record per book, each with the floor, the hand it was measured in
and where that floor came from. `calibrate` writes it and `doubt` reads it, and neither has to import the other to
do its half: the file is the contract between them."""
from __future__ import annotations

import json
from pathlib import Path

VERSION = 1  # the store carries it: a floor recorded by an older rule has to be readable as one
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


def floor_for(path: str | Path, book: str) -> tuple[float, str, dict]:
    """The floor and the hand recorded for this book, or a refusal that says how to record them."""
    data = load(path)
    row = data["books"].get(str(book).strip())
    if not row:
        raise SystemExit(f"gwt-fetch doubt: no calibration for {book} in {path}; record it once with "
                         f"`gwt-fetch calibrate --book {book} --from SAMPLE` (or --floor PX)")
    return float(row["floor"]), str(row.get("script") or "humanistic"), row
