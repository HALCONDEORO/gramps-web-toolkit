"""Lote 32: `gwt-check tags` rechaza --json cuando la accion no es list, en vez de aceptarlo y no hacer nada."""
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
    return dump(tmp_path, tags=[{"handle": "a", "name": "tanda-uno"}, {"handle": "b", "name": "tanda-dos"}],
                people=[{"handle": "p", "gramps_id": "I1", "tag_list": ["a", "b"]}])


def run(capsys, *argv):
    code = cli.main(list(argv))
    out, err = capsys.readouterr()
    return code, out, err


@pytest.mark.parametrize("action", ["merge", "delete"])
def test_merge_and_delete_refuse_json_instead_of_ignoring_it(tmp_path, capsys, action):
    tree = tagged(tmp_path)
    names = tmp_path / "names.txt"
    names.write_text("tanda-uno\n")
    out_path = tmp_path / "out.jsonl"
    argv = ["tags", action, tree, "--from", str(names), "--out", str(out_path), "--ruling", "DEMO", "--json"]
    if action == "merge":
        argv += ["--into", "tanda-dos"]
    code, out, err = run(capsys, *argv)
    assert code == 2
    assert out == ""  # nothing written to stdout, no change list written either
    assert not out_path.exists()
    assert "--json is only for `tags list`" in err


def test_list_still_takes_json(tmp_path, capsys):
    code, out, _ = run(capsys, "tags", "list", tagged(tmp_path), "--json")
    assert code == 0
    assert {r["tag"]: r["uses"] for r in json.loads(out)} == {"tanda-dos": 1, "tanda-uno": 1}
