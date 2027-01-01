"""Lote 23: `geo --json` y `geo-fr --json` dicen lo mismo que sus tablas, fila a fila y en el mismo orden."""
import io
import json
from contextlib import redirect_stderr, redirect_stdout

from gwt_fetch import cli, geo, geo_fr


def args(argv):
    return cli.parser().parse_args(argv)


def run(fn, a, client=None):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = fn(a, client)
    return code, out.getvalue(), err.getvalue()


def spain(*places):
    made = {p: [{c: f"{p}-{c}" for c in geo.COLUMNS}] for p in places}
    return lambda client, q, types, province, limit: made.get(q, [])


def france(*places):
    made = {p: [{c: f"{p}-{c}" for c in geo_fr.COLUMNS}] for p in places}
    return lambda client, q, department, code, limit: made.get(q, [])


def test_geo_json_matches_the_table(monkeypatch):
    monkeypatch.setattr(geo, "geocode", spain("Almarzo", "Beniel"))
    argv = ["geo", "Almarzo", "Beniel", "--limit", "2"]
    code, table, _ = run(geo.run, args(argv))
    assert code == 0
    code, out, _ = run(geo.run, args(argv + ["--json"]))
    assert code == 0
    lines = table.strip().splitlines()
    assert lines[0].split("\t") == geo.COLUMNS
    want = [dict(zip(geo.COLUMNS, line.split("\t"))) for line in lines[1:]]
    assert len(want) == 2  # one candidate per place, in the order the places were given
    assert json.loads(out) == want


def test_geo_json_keeps_the_missing_place_on_stderr(monkeypatch):
    monkeypatch.setattr(geo, "geocode", spain("Almarzo"))
    code, out, err = run(geo.run, args(["geo", "Almarzo", "Nadie", "--json"]))
    assert code == 0
    assert len(json.loads(out)) == 1
    assert "no Municipio,poblacion match for 'Nadie'" in err


def test_geo_without_any_candidate_still_exits_1(monkeypatch):
    monkeypatch.setattr(geo, "geocode", spain())
    code, out, err = run(geo.run, args(["geo", "Nadie", "--json"]))
    assert code == 1
    assert json.loads(out) == []
    assert "no Municipio,poblacion match" in err


def test_geo_fr_json_matches_the_table(monkeypatch):
    monkeypatch.setattr(geo_fr, "geocode", france("Tours", "Blois"))
    argv = ["geo-fr", "Tours", "Blois"]
    code, table, _ = run(geo_fr.run, args(argv))
    assert code == 0
    code, out, _ = run(geo_fr.run, args(argv + ["--json"]))
    assert code == 0
    lines = table.strip().splitlines()
    assert lines[0].split("\t") == geo_fr.COLUMNS
    want = [dict(zip(geo_fr.COLUMNS, line.split("\t"))) for line in lines[1:]]
    assert len(want) == 2
    assert json.loads(out) == want


def test_geo_fr_json_keeps_the_missing_place_on_stderr(monkeypatch):
    monkeypatch.setattr(geo_fr, "geocode", france("Tours"))
    code, out, err = run(geo_fr.run, args(["geo-fr", "Tours", "Nulle-Part", "--json"]))
    assert code == 0
    assert len(json.loads(out)) == 1
    assert "no current French commune candidate for 'Nulle-Part'" in err
