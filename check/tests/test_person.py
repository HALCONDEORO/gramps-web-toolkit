import json
import os

from gwt_check.cli import main
from gwt_check.person import find, show
from gwt_check.tree import load

TREE = os.path.join(os.path.dirname(__file__), "..", "..", "examples", "tree.json.gz")


def test_find_folds_accents_and_case():
    ids = {r["id"] for r in find(load(TREE), "TOMAS ORTEGA")}
    assert ids == {"I0008"}


def test_find_by_surname_lists_every_bearer_sorted():
    rows = find(load(TREE), "ortega")
    assert len(rows) >= 8
    assert all("Ortega" in r["name"] for r in rows)


def test_find_by_gramps_id_and_limit():
    assert [r["id"] for r in find(load(TREE), "I0002")] == ["I0002"]
    assert len(find(load(TREE), "ortega", limit=3)) == 3


def test_find_with_no_match_is_empty_and_exits_1(capsys):
    assert find(load(TREE), "zzzz") == []
    assert main(["find", "zzzz", TREE]) == 1


def test_show_has_parents_spouse_children_and_events():
    r = show(load(TREE), "I0002")
    assert r["name"] == "Mateo Ortega Ruiz"
    assert [(f["father"]["id"], f["mother"]["id"]) for f in r["parents"]] == [("I0004", "I0005")]
    assert any(c["id"] == "I0001" for f in r["families"] for c in f["children"])
    assert {"Birth"} <= {e["type"] for e in r["events"]}


def test_show_unknown_id_is_none_and_exits_1():
    assert show(load(TREE), "I9999") is None
    assert main(["show", "I9999", TREE]) == 1


def test_json_output_parses(capsys):
    assert main(["show", "I0001", TREE, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["id"] == "I0001"
    assert main(["find", "Ortega", TREE, "--json", "--limit", "2"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 2


def _cited_tree_data():
    """Invented tree with citations: person I9001, birth event with one citation and note, one citation
    of her own. Names already swept for the fixtures; book, seats and views invented."""
    return {
        "people": [{"handle": "h1", "gramps_id": "I9001", "gender": 0,
                    "primary_name": {"first_name": "Lucia", "surname_list": [{"surname": "Zorvalo"}]},
                    "event_ref_list": [{"ref": "e1", "role": "Primary"}],
                    "parent_family_list": [], "family_list": [],
                    "citation_list": ["c2"], "note_list": []}],
        "families": [],
        "events": [{"handle": "e1", "gramps_id": "E9001", "type": {"string": "Birth"},
                    "date": {"text": "1699-04-20"}, "place": "pl1", "citation_list": ["c1"]}],
        "places": [{"handle": "pl1", "gramps_id": "P9001", "name": {"value": "Villaejemplo"}}],
        "citations": [{"handle": "c1", "gramps_id": "C9001", "page": "vista 12", "confidence": 2,
                       "source_handle": "s1", "note_list": ["n1"]},
                      {"handle": "c2", "gramps_id": "C9002", "page": "folio 3", "confidence": 2,
                       "source_handle": "s1", "note_list": []}],
        "sources": [{"handle": "s1", "gramps_id": "S9001",
                     "title": "Libro inventado de bautismos de Villaejemplo"}],
        "media": [], "notes": [{"handle": "n1", "gramps_id": "N9001",
                                "text": {"string": "Asiento inventado doce, filiacion cruzada entre vistas"}}],
        "repositories": [], "tags": [],
    }


def test_show_cites_lists_event_and_person_citations():
    from gwt_check.tree import Tree
    rec = show(Tree(_cited_tree_data()), "I9001", include_cites=True)
    cr = rec["events"][0]["citation_rows"][0]
    assert cr["id"] == "C9001"
    assert cr["source"] == "Libro inventado de bautismos de Villaejemplo"
    assert cr["page"] == "vista 12"
    assert set(cr) == {"id", "source", "page"}
    assert "Asiento inventado" not in json.dumps(cr)
    assert rec["citation_rows"][0]["id"] == "C9002"
    assert rec["citation_rows"][0]["page"] == "folio 3"


def test_show_without_cites_unchanged():
    from gwt_check.tree import Tree
    rec = show(Tree(_cited_tree_data()), "I9001")
    assert "citation_rows" not in rec
    assert "citation_rows" not in rec["events"][0]


def test_cli_cites_flag_prints_and_default_does_not(tmp_path, capsys):
    dump = tmp_path / "tree.json"
    dump.write_text(json.dumps(_cited_tree_data()), encoding="utf-8")
    assert main(["show", "I9001", str(dump), "--cites"]) == 0
    out = capsys.readouterr().out
    assert "C9001" in out and "vista 12" in out and "C9002" in out
    assert "Asiento inventado" not in out
    assert "N9001" not in out
    assert main(["show", "I9001", str(dump)]) == 0
    out = capsys.readouterr().out
    assert "C9001" not in out and "C9002" not in out


def test_cli_cites_json_carries_rows(tmp_path, capsys):
    dump = tmp_path / "tree.json"
    dump.write_text(json.dumps(_cited_tree_data()), encoding="utf-8")
    assert main(["show", "I9001", str(dump), "--cites", "--json"]) == 0
    rec = json.loads(capsys.readouterr().out)
    rows = rec["events"][0]["citation_rows"] + rec["citation_rows"]
    assert rows[0]["id"] == "C9001"
    assert all(set(r) == {"id", "source", "page"} for r in rows)
    assert "Asiento inventado" not in json.dumps(rows)
