"""estimates: the directs a load leaves without an act of their own, turned into the ops that date them."""
import copy

import pytest

from gwt_check import selftest

from gwt_apply import estimates

CLASSES = {"Person": "people", "Family": "families", "Event": "events", "Place": "places", "Citation": "citations",
           "Source": "sources", "Media": "media", "Note": "notes", "Repository": "repositories", "Tag": "tags"}


def tree_without_grandfather_birth():
    """El abuelo (I0004) sin bautismo propio: su hijo nacio en 1870, asi que una regla puede acotarlo."""
    data = copy.deepcopy(selftest.clean_tree())
    gil = next(p for p in data["people"] if p["gramps_id"] == "I0004")
    gil["event_ref_list"] = [r for r in gil["event_ref_list"] if r["ref"] != "hE0004"]
    gil["birth_ref_index"] = -1
    return data


def test_a_direct_without_his_own_act_gets_an_estimated_date_op():
    data = tree_without_grandfather_birth()
    ops = estimates.ops(data, CLASSES, "I0001")
    births = [o for o in ops if o["person"] == "I0004" and o["vital"] == "birth"]
    assert births, ops
    op = births[0]
    assert op["op"] == "estimated_date" and op["way"] == "about"
    assert 1830 <= op["year"] <= 1856  # antes del hijo de 1870, con la regla escrita al lado
    assert op["rule"] and op["events"], op


def test_a_direct_with_his_own_dated_act_gets_nothing():
    ops = estimates.ops(selftest.clean_tree(), CLASSES, "I0001")
    assert [o for o in ops if o["person"] == "I0004" and o["vital"] == "birth"] == []


def test_a_person_nothing_can_name_is_left_out():
    data = tree_without_grandfather_birth()
    ops = estimates.ops(data, CLASSES, "I0001", ref_of=lambda gid: None)
    assert ops == []


def test_the_hook_stops_the_run_when_the_report_modules_are_not_on_the_path(monkeypatch):
    # gwt-apply se puede usar solo, pero una persona no se escribe sin sus fechas estimadas: sin los modulos de
    # informe el paso no corre, y entonces el apply para en vez de dejar el hueco y seguir
    import sys as _sys
    monkeypatch.setitem(_sys.modules, "gwt_estimated_years", None)
    from gwt_apply import cli
    import types
    planner = types.SimpleNamespace(pending={("Person", "hP1"): {"handle": "hP1", "gramps_id": "I9000001"}},
                                    deleted=set())
    snap = {"objects": {"Person": [{"handle": "hP1", "gramps_id": "I9000001"}]}}
    with pytest.raises(SystemExit) as exc:
        cli._estimate_ops(snap, planner, [{"op": "add_person", "key": "p1", "ruling": "r"}], "I0001")
    assert "no person is written without their estimated dates" in str(exc.value)


def test_the_way_of_each_rule_says_which_side_of_the_year_the_fact_falls():
    """El way no es siempre "about": una regla que solo prueba que la persona vivia ese ano da after, y la que la
    situa antes (un padrino vivo en un bautismo) da before. Es lo que el Estudio tumbo en #1239."""
    person = {"handle": "h1", "gramps_id": "I0001", "event_ref_list": [], "family_list": [],
              "parent_family_list": [], "note_list": []}
    T = estimates.tree_from({"Person": [person], "Event": []}, CLASSES)
    rows = [dict(person="I0001", birth=dict(cls="estimated", year=1765, rule="padrino"),
                 death=dict(cls="estimated", year=1860, rule="burial")),
            dict(person="I0001", birth=dict(cls="estimated", year=1800, rule="event-25"),
                 death=dict(cls="estimated", year=1850, rule="last-event"))]
    ops = estimates._ops_from(T, rows, lambda gid: gid)
    ways = {(o["vital"], o["rule"]): o["way"] for o in ops}
    assert ways[("birth", "padrino")] == "before", ways
    assert ways[("birth", "event-25")] == "before", ways
    assert ways[("death", "burial")] == "about", ways
    assert ways[("death", "last-event")] == "after", ways


def test_a_death_that_would_rest_on_the_only_act_falls_through_to_the_next_rule():
    """Bautismo de 1870 y un hijo nacido en 1900: el unico acto propio no acota la muerte, pero el hijo si, y la
    estimacion sale "after 1900" en vez de perderse. El Estudio lo tumbo en #1239."""
    person = {"handle": "h1", "gramps_id": "I0001", "event_ref_list": [{"ref": "e1", "role": "Primary"}],
              "family_list": ["f1"], "parent_family_list": [], "note_list": []}
    event = {"handle": "e1", "type": {"string": "Baptism"}, "date": {"year": 1870, "dateval": [0, 0, 1870, False]}}
    T = estimates.tree_from({"Person": [person], "Event": [event]}, CLASSES)
    rows = [dict(person="I0001", birth=dict(cls="no-date"),
                 death=dict(cls="estimated", year=1870, rule="last-event",
                            candidates={"last-event": 1870, "children-born": 1900}))]
    ops = estimates._ops_from(T, rows, lambda gid: gid)
    deaths = [o for o in ops if o["vital"] == "death"]
    assert len(deaths) == 1, ops
    assert (deaths[0]["rule"], deaths[0]["year"], deaths[0]["way"]) == ("children-born", 1900, "after"), deaths
