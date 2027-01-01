"""`gazeta search --json` and `boe search --json`: the same rows the TSV prints, as objects."""
import json

from gwt_fetch import boe, cli, gazeta


def _args(argv):
    return cli.parser().parse_args(argv)


def _rows(columns):
    return [{c: '%s-1' % c for c in columns}]


def test_gazeta_search_json_carries_the_tsv_rows(capsys, monkeypatch):
    rows = _rows(gazeta.COLUMNS)
    monkeypatch.setattr(gazeta, "search", lambda client, **kw: rows)
    assert gazeta.run(_args(["gazeta", "search", "--text", "Betanzos", "--json"]), None) == 0
    out = capsys.readouterr()
    assert json.loads(out.out) == rows
    assert "result(s)" in out.err  # the count stays a diagnostic, not part of the JSON


def test_gazeta_search_without_json_still_prints_the_table(capsys, monkeypatch):
    rows = _rows(gazeta.COLUMNS)
    monkeypatch.setattr(gazeta, "search", lambda client, **kw: rows)
    assert gazeta.run(_args(["gazeta", "search", "--text", "Betanzos"]), None) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert lines[0].split("\t") == gazeta.COLUMNS
    assert lines[1].split("\t")[0] == "ref-1"


def test_boe_search_json_carries_the_tsv_rows(capsys, monkeypatch):
    rows = _rows(boe.COLUMNS)
    monkeypatch.setattr(boe, "search", lambda client, **kw: rows)
    assert boe.run(_args(["boe", "search", "--text", "Betanzos", "--json"]), None) == 0
    out = capsys.readouterr()
    assert json.loads(out.out) == rows


def test_boe_search_without_json_still_prints_the_table(capsys, monkeypatch):
    rows = _rows(boe.COLUMNS)
    monkeypatch.setattr(boe, "search", lambda client, **kw: rows)
    assert boe.run(_args(["boe", "search", "--text", "Betanzos"]), None) == 0
    assert capsys.readouterr().out.strip().splitlines()[0].split("\t") == boe.COLUMNS
