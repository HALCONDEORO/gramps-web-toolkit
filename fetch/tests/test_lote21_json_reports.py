"""Lote 21: `viewmap --json` and `folio --json` say what their tables say, and
`digibib --json` refuses to be silently ignored when there is no `--list` to describe."""
import csv
import io
import json
import os

import pytest

from gwt_fetch import cli, digibib, folio, viewmap


def args(argv):
    return cli.parser().parse_args(argv)


def run(fn, a, client=None):
    out, err = io.StringIO(), io.StringIO()
    import contextlib
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = fn(a, client)
    return code, out.getvalue(), err.getvalue()


def folder(tmp_path):
    (tmp_path / "manifest.tsv").write_text("file\nv0001.jpg\nv0002.jpg\nv0003.jpg\n", encoding="utf-8")
    for name, size in (("v0001.jpg", 4000), ("v0002.jpg", 4000), ("v0003.jpg", 100)):
        (tmp_path / name).write_bytes(b"x" * size)
    return str(tmp_path)


def test_viewmap_json_has_the_same_rows_as_the_tsv(tmp_path):
    where = folder(tmp_path)
    code, table, _ = run(viewmap.run, args(["viewmap", "--folder", where]))
    assert code == 0
    code, out, _ = run(viewmap.run, args(["viewmap", "--folder", where, "--json"]))
    assert code == 0
    want = list(csv.DictReader(io.StringIO(table), delimiter="\t"))
    assert want and [r["file"] for r in want] == ["v0001.jpg", "v0002.jpg", "v0003.jpg"]
    assert json.loads(out) == want
    assert json.loads(out)[2]["flag"]  # the flag travels in the JSON too, whatever it says


def test_viewmap_json_also_writes_the_report_when_asked(tmp_path):
    where = folder(tmp_path)
    code, out, _ = run(viewmap.run, args(["viewmap", "--folder", where, "--json", "--write"]))
    assert code == 0
    assert len(json.loads(out)) == 3
    written = (tmp_path / "viewmap.tsv").read_text(encoding="utf-8")
    assert written.splitlines()[0] == "file\tbytes\tratio_to_median\tflag"


def test_folio_json_matches_the_two_columns():
    argv = ["folio", "--views", "12-14", "--corner", "top-right"]
    code, table, _ = run(folio.run, args(argv))
    assert code == 0
    code, out, _ = run(folio.run, args(argv + ["--json"]))
    assert code == 0
    pairs = [line.split("\t") for line in table.strip().splitlines()]
    assert len(pairs) == 3
    assert json.loads(out) == [{"view": int(view), "folio": int(folio)} for view, folio in pairs]


def test_digibib_json_without_list_is_refused():
    a = args(["digibib", "--json", "https://bv.example/es/catalogo_imagenes/grupo.do?path=5"])
    with pytest.raises(SystemExit, match="needs --list"):
        digibib.run(a, None)
