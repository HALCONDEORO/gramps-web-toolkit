"""`names --json` and `europeana --json`: the same items the TSV prints, as objects."""
import json
import os

from gwt_fetch import cli, europeana, names


def _args(argv):
    return cli.parser().parse_args(argv)


def _stub_names(monkeypatch):
    monkeypatch.setattr(names, "problem", lambda args: None)
    monkeypatch.setattr(names, "parse_person", lambda spec: ("Ana", "Zorvalo"))
    monkeypatch.setattr(names, "collect", lambda client, args, given, surnames: {
        "BOE-A-1748-232": ("Gaceta de Madrid", {"date": "1748-06-18"}, "Zorvalo")})

    class Store:
        def __init__(self, out):
            pass

        def find(self, name):
            return None

    monkeypatch.setattr(names, "Store", Store)
    monkeypatch.setattr(names.gazeta, "fetch", lambda client, ref, store: 0)


def test_names_json_carries_the_items(monkeypatch, capsys, tmp_path):
    _stub_names(monkeypatch)
    assert names.run(_args(["names", "Ana/Zorvalo", "--json", "--out", str(tmp_path)]), None) == 0
    out = capsys.readouterr()
    data = json.loads(out.out)
    assert len(data) == 1
    assert set(data[0]) == set(names.COLUMNS)
    assert data[0]["ref"] == "BOE-A-1748-232"
    assert "item(s)" in out.err  # the count stays a diagnostic


def test_names_without_json_still_prints_the_table(monkeypatch, capsys, tmp_path):
    _stub_names(monkeypatch)
    assert names.run(_args(["names", "Ana/Zorvalo", "--out", str(tmp_path)]), None) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert lines[0].split("\t") == names.COLUMNS
    assert lines[1].split("\t")[1] == "BOE-A-1748-232"


class _Client:
    def json(self, url, params=None):
        return {"success": True, "totalResults": 1, "items": [{
            "id": "/1/item", "title": ["Un titulo"], "dataProvider": ["Una institucion"],
            "rights": ["http://creativecommons.org/publicdomain/mark/1.0/"],
            "year": ["1870"], "type": "TEXT", "guid": "https://example.invalid/1",
            "edmIsShownBy": ["https://example.invalid/1.jpg"], "provider": ["Hispana"]}]}


def test_europeana_json_carries_the_items(monkeypatch, capsys):
    monkeypatch.setenv("EUROPEANA_KEY", "k")
    args = _args(["europeana", "Zorvalo", "--rows", "1", "--json"])
    assert europeana.run(args, _Client()) == 0
    out = capsys.readouterr()
    data = json.loads(out.out)
    assert len(data) == 1
    assert set(data[0]) == set(europeana.COLUMNS)


def test_europeana_without_json_still_prints_the_table(monkeypatch, capsys):
    monkeypatch.setenv("EUROPEANA_KEY", "k")
    args = _args(["europeana", "Zorvalo", "--rows", "1"])
    assert europeana.run(args, _Client()) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert lines[0].split("\t") == europeana.COLUMNS
