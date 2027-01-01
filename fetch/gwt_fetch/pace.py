"""One pace per host, kept on disk, so two readers do not add their rhythm as if they were one.

A run that asks an archive forty times in a row gets cut off, and it does not matter whether the forty came from
one command or from two commands in the same run: the archive counts requests, not processes. The gap therefore
lives in a file per host (`$GWT_PACE_DIR`, or `~/.cache/gwt-fetch/ritmo/<host>.json`), and every client reads it
before asking. The file holds when the last request went out; the next one waits what is left of the gap.

Nothing here decides to stop: a refusal is the client's business (see `Client(stop_on_refusal=True)`), and this
module only keeps the rhythm that makes a refusal less likely. The file smooths the pace; it is not a lock: two
processes that read it at the same instant can both decide to wait, and two that write it at the same instant keep
the later record. That is enough for a pace, and a lock would cost more than it saves.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path


def pace_dir() -> Path:
    """Where the per-host files live: `GWT_PACE_DIR` if it is set, the user's cache otherwise."""
    return Path(os.environ.get('GWT_PACE_DIR') or Path.home() / '.cache' / 'gwt-fetch' / 'ritmo')


def pace_file(host: str) -> Path:
    """One file per host, named by a slug of it: a host with a port or an odd character is still one safe name."""
    slug = re.sub(r'[^a-z0-9.-]+', '_', host.strip().lower()).strip('._') or 'host'
    return pace_dir() / f'{slug}.json'


def last_request(host: str) -> float:
    """When the last request to this host went out, by the clock that recorded it; 0.0 when there is no record."""
    try:
        return float(json.loads(pace_file(host).read_text(encoding='utf-8')).get('last', 0.0))
    except (OSError, ValueError, TypeError, AttributeError):
        return 0.0


def wait_for(host: str, gap: float, *, clock=time.time, sleep=time.sleep) -> float:
    """Wait what is left of `gap` since the last request to `host`, record this one and answer the seconds waited.

    A gap of zero waits nothing and records nothing: a client with no rhythm is not a client asking an archive.
    The record is written even when the wait could not be, so a read-only home still keeps the rhythm in memory
    for the rest of the run (the client's own dictionary does that) and never breaks a fetch."""
    if gap <= 0:
        return 0.0
    # a record from before a reboot can be newer than this clock: the wait is never longer than the gap
    waited = min(gap, max(0.0, gap - (clock() - last_request(host))))
    if waited:
        sleep(waited)
    try:
        pace_dir().mkdir(parents=True, exist_ok=True)
        pace_file(host).write_text(json.dumps({'last': clock(), 'gap': gap}), encoding='utf-8')
    except OSError:
        pass
    return waited
