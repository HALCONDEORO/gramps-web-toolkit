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


def _locators_tree_data():
    data = _cited_tree_data()
    data["citations"][1]["private"] = True          # C9002 privada: no sale
    data["citations"].append({"handle": "c3", "gramps_id": "C9003", "page": "vista 99",
                              "confidence": 2, "source_handle": "s2", "note_list": []})
    data["sources"].append({"handle": "s2", "gramps_id": "S9002",
                            "title": "Fuente privada inventada", "private": True})
    data["events"][0]["citation_list"].append("c3")  # fuente privada: no sale
    return data


def test_locators_text_minimal(tmp_path, capsys):
    dump = tmp_path / "tree.json"
    dump.write_text(json.dumps(_locators_tree_data()), encoding="utf-8")
    assert main(["show", "I9001", str(dump), "--locators"]) == 0
    out = capsys.readouterr().out
    assert "C9001" in out and "S9001" in out and "vista 12" in out
    assert "Libro inventado" not in out          # sin título de fuente
    assert "Asiento inventado" not in out        # sin nota de cita
    assert "C9002" not in out                    # cita privada excluida
    assert "C9003" not in out                    # fuente privada excluida
    assert "confidence" not in out


def test_locators_json_minimal(tmp_path, capsys):
    dump = tmp_path / "tree.json"
    dump.write_text(json.dumps(_locators_tree_data()), encoding="utf-8")
    assert main(["show", "I9001", str(dump), "--locators", "--json"]) == 0
    rec = json.loads(capsys.readouterr().out)
    rows = rec["events"][0]["citation_rows"]
    assert rows == [{"id": "C9001", "source": "S9001", "page": "vista 12"}]
    assert "notes" not in rec or rec["notes"] == []
    assert all(set(r) == {"id", "source", "page"} for r in rec.get("citation_rows", []))


def _locators_free_text_data():
    data = _locators_tree_data()
    data["citations"].append({"handle": "c4", "gramps_id": "C9004",
                              "page": "vista 12 y nota marginal inventada",
                              "confidence": 2, "source_handle": "s1", "note_list": []})
    data["events"][0]["citation_list"].append("c4")
    data["people"][0]["note_list"] = ["n2"]
    data["notes"].append({"handle": "n2", "gramps_id": "N9002",
                          "text": {"string": "Nota directa inventada de la persona"}})
    return data


def test_locators_omit_free_text_page_and_person_note_text(tmp_path, capsys):
    dump = tmp_path / "tree.json"
    dump.write_text(json.dumps(_locators_free_text_data()), encoding="utf-8")
    assert main(["show", "I9001", str(dump), "--locators"]) == 0
    out = capsys.readouterr().out
    assert "C9004" in out
    assert "nota marginal inventada" not in out
    assert "N9002" not in out
    assert "Nota directa inventada" not in out


def test_locators_json_omits_free_text_page_and_person_notes(tmp_path, capsys):
    dump = tmp_path / "tree.json"
    dump.write_text(json.dumps(_locators_free_text_data()), encoding="utf-8")
    assert main(["show", "I9001", str(dump), "--locators", "--json"]) == 0
    rec = json.loads(capsys.readouterr().out)
    rows = rec["events"][0]["citation_rows"]
    assert {"id": "C9004", "source": "S9001"} in rows
    assert "notes" not in rec
    assert "Nota directa inventada" not in json.dumps(rec)
    assert "nota marginal inventada" not in json.dumps(rec)


def _locators_private_records_data():
    data = _locators_tree_data()
    data["events"].append({"handle": "e2", "gramps_id": "E9002", "type": {"string": "Death"},
                           "date": {"text": "1701-01-01"}, "place": "pl1",
                           "citation_list": ["c5"], "private": True})  # evento privado: no sale
    data["events"].append({"handle": "e3", "gramps_id": "E9003", "type": {"string": "Burial"},
                           "date": {"text": "1701-01-03"}, "place": "pl1",
                           "citation_list": ["c2"]})  # solo citas privadas: el evento no sale
    data["citations"].append({"handle": "c5", "gramps_id": "C9005", "page": "acta 7",
                              "confidence": 2, "source_handle": "s1", "note_list": []})
    data["people"][0]["event_ref_list"].append({"ref": "e2", "role": "Primary"})
    data["people"][0]["event_ref_list"].append({"ref": "e3", "role": "Primary"})
    return data


def test_locators_text_omit_private_events_and_hintless(tmp_path, capsys):
    dump = tmp_path / "tree.json"
    dump.write_text(json.dumps(_locators_private_records_data()), encoding="utf-8")
    assert main(["show", "I9001", str(dump), "--locators"]) == 0
    out = capsys.readouterr().out
    assert "event E9001" in out and "C9001" in out
    assert "E9002" not in out                     # evento privado sin rastro
    assert "C9005" not in out                     # sus citas tampoco salen
    assert "E9003" not in out                     # evento sin localizadores omitido
    assert "C9002" not in out
    assert "private" not in out                   # ningún indicio indirecto


def test_locators_json_omit_private_events_and_hintless(tmp_path, capsys):
    dump = tmp_path / "tree.json"
    dump.write_text(json.dumps(_locators_private_records_data()), encoding="utf-8")
    assert main(["show", "I9001", str(dump), "--locators", "--json"]) == 0
    rec = json.loads(capsys.readouterr().out)
    assert [e["id"] for e in rec["events"]] == ["E9001"]
    assert "E9002" not in json.dumps(rec) and "C9005" not in json.dumps(rec)
    assert "E9003" not in json.dumps(rec)


def test_locators_private_person_is_like_missing_text(tmp_path, capsys):
    data = _locators_tree_data()
    data["people"][0]["private"] = True
    dump = tmp_path / "tree.json"
    dump.write_text(json.dumps(data), encoding="utf-8")
    assert main(["show", "I9001", str(dump), "--locators"]) == 1
    captured = capsys.readouterr()
    out, err = captured.out, captured.err
    assert out == ""                              # nada en la salida transferible
    assert err.strip() == "no person I9001"       # igual que una persona inexistente


def test_locators_private_person_is_like_missing_json(tmp_path, capsys):
    data = _locators_tree_data()
    data["people"][0]["private"] = True
    dump = tmp_path / "tree.json"
    dump.write_text(json.dumps(data), encoding="utf-8")
    assert main(["show", "I9001", str(dump), "--locators", "--json"]) == 1
    captured = capsys.readouterr()
    out, err = captured.out, captured.err
    assert out == ""
    assert err.strip() == "no person I9001"


def _locators_private_link_data():
    data = _locators_tree_data()
    data["events"].append({"handle": "e4", "gramps_id": "E9004", "type": {"string": "Marriage"},
                           "date": {"text": "1720-02-02"}, "place": "pl1", "citation_list": ["c6"]})
    data["citations"].append({"handle": "c6", "gramps_id": "C9006", "page": "imagen 45",
                              "confidence": 2, "source_handle": "s1", "note_list": []})
    # vínculo privado persona->evento aunque persona y evento sean públicos: no sale
    data["people"][0]["event_ref_list"].append({"ref": "e4", "role": "Primary", "private": True})
    return data


def test_locators_text_private_link_hides_public_event(tmp_path, capsys):
    dump = tmp_path / "tree.json"
    dump.write_text(json.dumps(_locators_private_link_data()), encoding="utf-8")
    assert main(["show", "I9001", str(dump), "--locators"]) == 0
    out = capsys.readouterr().out
    assert "event E9001" in out and "C9001" in out   # control público intacto
    assert "E9004" not in out                        # el vínculo privado oculta el evento
    assert "C9006" not in out                        # y su cita, aunque sea pública


def test_locators_json_private_link_hides_public_event(tmp_path, capsys):
    dump = tmp_path / "tree.json"
    dump.write_text(json.dumps(_locators_private_link_data()), encoding="utf-8")
    assert main(["show", "I9001", str(dump), "--locators", "--json"]) == 0
    rec = json.loads(capsys.readouterr().out)
    assert [e["id"] for e in rec["events"]] == ["E9001"]
    assert "E9004" not in json.dumps(rec) and "C9006" not in json.dumps(rec)


def test_locators_public_link_control_text_and_json(tmp_path, capsys):
    data = _locators_private_link_data()
    data["people"][0]["event_ref_list"][-1] = {"ref": "e4", "role": "Primary"}  # vínculo público
    dump = tmp_path / "tree.json"
    dump.write_text(json.dumps(data), encoding="utf-8")
    assert main(["show", "I9001", str(dump), "--locators"]) == 0
    out = capsys.readouterr().out
    assert "event E9004" in out and "cite C9006 source S9001 page imagen 45" in out
    assert main(["show", "I9001", str(dump), "--locators", "--json"]) == 0
    rec = json.loads(capsys.readouterr().out)
    assert [e["id"] for e in rec["events"]] == ["E9001", "E9004"]
    assert {"id": "C9006", "source": "S9001", "page": "imagen 45"} in rec["events"][1]["citation_rows"]


def _locators_malformed_marks_data():
    data = _locators_tree_data()
    data["events"].append({"handle": "e4", "gramps_id": "E9004", "type": {"string": "Marriage"},
                           "date": {"text": "1720-02-02"}, "place": "pl1", "citation_list": ["c6"]})
    data["events"].append({"handle": "e5", "gramps_id": "E9005", "type": {"string": "Death"},
                           "date": {"text": "1721-03-03"}, "place": "pl1", "citation_list": ["c7"],
                           "private": 1})  # marca mal formada: 1 en vez de true
    data["citations"].append({"handle": "c6", "gramps_id": "C9006", "page": "imagen 45",
                              "confidence": 2, "source_handle": "s1", "note_list": []})
    data["citations"].append({"handle": "c7", "gramps_id": "C9007", "page": "acta 8",
                              "confidence": 2, "source_handle": "s1", "note_list": []})
    data["citations"].append({"handle": "c8", "gramps_id": "C9008", "page": "folio 9",
                              "confidence": 2, "source_handle": "s1", "note_list": [],
                              "private": "TRUE"})  # marca mal formada: texto
    data["people"][0]["event_ref_list"] = [
        {"ref": "e1", "role": "Primary"},
        {"ref": "e4", "role": "Primary", "private": "yes"},   # vínculo con marca mal formada
        {"ref": "e5", "role": "Primary"},
        "e4",                                                 # referencia mal formada: no es objeto
    ]
    data["people"][0]["citation_list"] = ["c8"]
    return data


def test_locators_text_malformed_privacy_marks_still_hide(tmp_path, capsys):
    dump = tmp_path / "tree.json"
    dump.write_text(json.dumps(_locators_malformed_marks_data()), encoding="utf-8")
    assert main(["show", "I9001", str(dump), "--locators"]) == 0
    out = capsys.readouterr().out
    assert "event E9001" in out and "C9001" in out   # control público intacto
    for hidden in ("E9004", "C9006", "E9005", "C9007", "C9008"):
        assert hidden not in out, hidden


def test_locators_json_malformed_privacy_marks_still_hide(tmp_path, capsys):
    dump = tmp_path / "tree.json"
    dump.write_text(json.dumps(_locators_malformed_marks_data()), encoding="utf-8")
    assert main(["show", "I9001", str(dump), "--locators", "--json"]) == 0
    rec = json.loads(capsys.readouterr().out)
    assert [e["id"] for e in rec["events"]] == ["E9001"]
    assert rec["citation_rows"] == []
    assert all(h not in json.dumps(rec) for h in ("E9004", "C9006", "E9005", "C9007", "C9008"))


def test_locators_malformed_person_mark_is_like_missing(tmp_path, capsys):
    data = _locators_tree_data()
    data["people"][0]["private"] = 1
    dump = tmp_path / "tree.json"
    dump.write_text(json.dumps(data), encoding="utf-8")
    assert main(["show", "I9001", str(dump), "--locators"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.strip() == "no person I9001"


def test_locators_false_mark_still_shows(tmp_path, capsys):
    data = _locators_tree_data()
    data["events"][0]["private"] = False   # falso booleano real: visible
    dump = tmp_path / "tree.json"
    dump.write_text(json.dumps(data), encoding="utf-8")
    assert main(["show", "I9001", str(dump), "--locators"]) == 0
    out = capsys.readouterr().out
    assert "event E9001" in out and "C9001" in out
