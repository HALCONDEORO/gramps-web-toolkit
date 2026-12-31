"""cache: what the folder of answers holds, and the purge that takes the old copies out."""
import json

from gwt_fetch import cache, cli
from gwt_fetch.tile_cache import Cache

DAY = 86400.0


def _filled(tmp_path, ages):
    """A cache with one copy per age in days, each written at the clock that puts it that far back."""
    import time

    base = time.time()
    for days in ages:
        Cache(tmp_path, clock=lambda days=days: base - days * DAY).write(f"https://example.invalid/{days}.json",
                                                                        '{"ok": true}', "etag")
    return Cache(tmp_path)


def test_the_folder_says_how_many_copies_and_how_old_the_oldest_is(tmp_path):
    _filled(tmp_path, [1, 40])
    got = cache.stats(tmp_path)
    assert got["copies"] == 2
    assert got["oldest_days"] == 40.0
    assert got["bytes"] > 0


def test_the_purge_takes_the_old_and_keeps_the_fresh(tmp_path):
    live = _filled(tmp_path, [1, 40])
    got = live.purge(30 * DAY)
    assert len(got["removed"]) == 1
    assert got["kept"] == 1
    kept = [entry["url"] for _, entry in live.entries()]
    assert kept == ["https://example.invalid/1.json"]  # la copia fresca sigue y la vieja no


def test_a_dry_run_names_the_copies_and_deletes_nothing(tmp_path):
    live = _filled(tmp_path, [1, 40, 90])
    before = sorted(tmp_path.rglob("*.json"))
    got = live.purge(30 * DAY, dry_run=True)
    assert len(got["removed"]) == 2
    assert sorted(tmp_path.rglob("*.json")) == before


def test_a_copy_that_does_not_parse_goes_and_is_counted_apart(tmp_path):
    live = _filled(tmp_path, [1])
    junk = tmp_path / "aa" / "junk.json"
    junk.parent.mkdir(parents=True, exist_ok=True)
    junk.write_text("{not json", encoding="utf-8")
    got = live.purge(30 * DAY)
    assert got["unreadable"] == 1
    assert not junk.exists()
    assert got["kept"] == 1


def test_a_shard_folder_left_empty_goes_with_the_copy(tmp_path):
    live = _filled(tmp_path, [40])
    shard = next(p.parent for p in tmp_path.rglob("*.json"))
    live.purge(30 * DAY)
    assert not shard.exists()


def test_a_copy_that_cannot_go_is_not_counted_as_removed(tmp_path, monkeypatch):
    live = _filled(tmp_path, [40])
    import pathlib

    def refuse(self):
        raise OSError("read only")

    monkeypatch.setattr(pathlib.Path, "unlink", refuse)
    got = live.purge(30 * DAY)
    assert got["removed"] == []
    assert got["kept"] == 1


def test_the_command_purges_and_says_what_went(tmp_path, capsys):
    _filled(tmp_path, [1, 40])
    args = type("A", (), {"folder": str(tmp_path), "older_than": 30.0, "dry_run": False, "json": True})()
    assert cache.run(args, None) == 0
    row = json.loads(capsys.readouterr().out)[0]
    assert row["removed"] == "1" and row["kept"] == "1" and row["bytes_freed"] != "0"


def test_nothing_to_purge_exits_one(tmp_path, capsys):
    _filled(tmp_path, [1])
    args = type("A", (), {"folder": str(tmp_path), "older_than": 30.0, "dry_run": False, "json": True})()
    assert cache.run(args, None) == 1
    assert json.loads(capsys.readouterr().out)[0]["removed"] == "0"


def test_without_an_age_it_only_counts(tmp_path, capsys):
    _filled(tmp_path, [3])
    args = type("A", (), {"folder": str(tmp_path), "older_than": None, "dry_run": False, "json": True})()
    assert cache.run(args, None) == 0
    row = json.loads(capsys.readouterr().out)[0]
    assert row["copies"] == "1" and row["oldest_days"] == "3.0"


def test_a_folder_that_is_not_there_is_an_error(tmp_path, capsys):
    args = type("A", (), {"folder": str(tmp_path / "nope"), "older_than": 30.0, "dry_run": False, "json": False})()
    assert cache.run(args, None) == 2
    assert "nope" in capsys.readouterr().err


def test_cache_reads_no_network(tmp_path, monkeypatch):
    from gwt_fetch import net

    monkeypatch.setattr(net, "Client", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no network")))
    _filled(tmp_path, [40])
    assert cli.main(["cache", "--folder", str(tmp_path), "--older-than", "30"]) == 0
