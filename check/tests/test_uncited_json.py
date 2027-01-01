import json

from gwt_check import cli


ROWS = [{"event": "e1", "type": "Marriage", "date": "1801", "markable": True},
        {"event": "e2", "type": "Death", "date": "1802", "markable": False}]


def test_uncited_json_carries_the_rows_and_the_markable_count(tmp_path, capsys, monkeypatch):
    """--json gives the rows the plain table prints, plus how many of them can be marked, and the table stays."""
    monkeypatch.setattr(cli, "_dumped", lambda tree: "dump")
    monkeypatch.setattr(cli.bulk, "uncited", lambda tree: ROWS)
    dump = tmp_path / "dump.json"
    dump.write_text("{}", encoding="utf-8")
    assert cli.main(["uncited", str(dump), "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {"rows": ROWS, "markable": 1}
    assert cli.main(["uncited", str(dump)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "event\ttype\tdate\tmarkable"
    assert lines[1] == "e1\tMarriage\t1801\tyes"
