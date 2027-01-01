"""Lote 31: `gwt-check tags list --json` da los mismos recuentos que la tabla, como objetos."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apply"))
from gwt_check import cli

TYPES = ("people", "families", "events", "places", "sources", "citations", "repositories", "media", "notes", "tags")


def dump(tmp_path, **objects):
    path = tmp_path / "d.json"
    path.write_text(json.dumps({"objects": {t: objects.get(t, []) for t in TYPES}}))
    return str(path)


def tagged(tmp_path):
    # invented tags and people: two tags on one person, one of them shared with a note, and a tag nobody uses
    return dump(tmp_path, tags=[{"handle": "a", "name": "tanda-uno"}, {"handle": "b", "name": "tanda-dos"},
                                {"handle": "c", "name": "sin-uso"}],
                people=[{"handle": "p", "gramps_id": "I1", "tag_list": ["a", "b"]}],
                notes=[{"handle": "n", "gramps_id": "N1", "tag_list": ["b"]}])


def run(capsys, *argv):
    code = cli.main(list(argv))
    out, err = capsys.readouterr()
    return code, out, err


def test_tags_list_json_is_the_same_counts_as_the_table(tmp_path, capsys):
    tree = tagged(tmp_path)
    code, out, _ = run(capsys, "tags", "list", tree)
    assert code == 0
    table = [line.split("\t") for line in out.splitlines()]
    code, out, _ = run(capsys, "tags", "list", tree, "--json")
    assert code == 0
    rows = json.loads(out)
    assert [[str(r["uses"]), r["tag"]] for r in rows] == table
    assert [r["tag"] for r in rows] == ["sin-uso", "tanda-dos", "tanda-uno"]  # sorted, as the table prints them


def test_tags_list_json_counts_every_use(tmp_path, capsys):
    code, out, _ = run(capsys, "tags", "list", tagged(tmp_path), "--json")
    assert code == 0
    assert {r["tag"]: r["uses"] for r in json.loads(out)} == {"sin-uso": 0, "tanda-dos": 2, "tanda-uno": 1}


def test_tags_list_json_with_no_tags_is_an_empty_list(tmp_path, capsys):
    code, out, _ = run(capsys, "tags", "list", dump(tmp_path), "--json")
    assert (code, json.loads(out)) == (0, [])


def test_without_the_flag_the_table_is_the_same(tmp_path, capsys):
    code, out, _ = run(capsys, "tags", "list", tagged(tmp_path))
    assert out.splitlines()[0] == "0\tsin-uso"  # a tag nobody carries is still listed, with its zero
