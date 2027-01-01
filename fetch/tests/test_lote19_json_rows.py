"""Lote 19: `europeana --json` answers with the same --rows cut and the same count
line as the table, and `digibib --list --json` prints the listing as one JSON document."""
import json

from gwt_fetch import cli, digibib, europeana
from test_fetch import FakeClient, Resp, ns


class Many:
    """A client that answers with `n` items on the first call, then nothing."""

    def __init__(self, n):
        self.n = n
        self.served = False

    def json(self, url, **kw):
        if self.served:
            return {"success": True, "items": [], "totalResults": self.n}
        self.served = True
        items = [{"id": f"/{i}", "title": f"Item {i}", "year": "1900",
                  "dataProvider": ["P"], "provider": ["P"], "type": "TEXT",
                  "rights": "http://creativecommons.org/publicdomain/mark/1.0/",
                  "guid": f"https://e.example/{i}"} for i in range(self.n)]
        return {"success": True, "items": items, "totalResults": self.n}


def test_europeana_json_cuts_to_rows_and_counts_like_the_table(monkeypatch, capsys):
    monkeypatch.setenv("EUROPEANA_KEY", "k")
    args = cli.parser().parse_args(["europeana", "Zorvalo", "--rows", "2", "--json"])
    assert europeana.run(args, Many(5)) == 0
    out = capsys.readouterr()
    assert len(json.loads(out.out)) == 2
    assert "gwt-fetch: 2 record(s)" in out.err


def test_europeana_table_and_json_agree_on_the_count(monkeypatch, capsys):
    monkeypatch.setenv("EUROPEANA_KEY", "k")
    args = cli.parser().parse_args(["europeana", "Zorvalo", "--rows", "2"])
    assert europeana.run(args, Many(5)) == 0
    out = capsys.readouterr()
    assert len(out.out.strip().splitlines()) == 3  # header + 2 rows
    assert "gwt-fetch: 2 record(s)" in out.err


def test_digibib_list_json_prints_one_document(capsys, tmp_path):
    base = "https://bv.example/es/catalogo_imagenes/grupo.do"
    def page(url, params):
        if "presentacion=pagina" in url:
            n = url.split("posicion=")[1].split("&")[0]
            return Resp(f"<img src=\"../catalogo_imagenes/imagen_id.do?idImagen=90{n}&formato=jpg\">")
        return Resp("<title>BV &gt; Diario 1900</title><a href='x?numPags=3'>")
    c = FakeClient({base + "*": page})
    assert digibib.run(ns(url=base + "?path=5", out=str(tmp_path), pages="2-3", list=True, json=True), c) == 0
    got = json.loads(capsys.readouterr().out)
    assert [r["page"] for r in got] == [2, 3]
    assert "idImagen=902&formato=jpg" in got[0]["image"] and got[0]["label"].endswith("p. 2")
    assert not (tmp_path / "manifest.tsv").exists()


def test_digibib_list_json_single_file_object(capsys, tmp_path):
    url = "https://arq.example/gl/catalogo_imagenes/grupo.do?path=9"
    c = FakeClient({url: Resp(b"%PDF-1.7", "application/pdf")})
    assert digibib.run(ns(url=url, out=str(tmp_path), list=True, json=True), c) == 0
    got = json.loads(capsys.readouterr().out)
    assert got == [{"page": 1, "label": "document", "image": url}]
