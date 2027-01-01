"""--continue-on-error: an error no longer ends the run, a conflict still does, and no op is written blind.

The writer's case: a `PUT` that landed came back as a readback that differs, the run stopped, and fifteen ops were
left unrun — ops that had nothing to do with the one that failed. The flag exists so that one bad op does not cost the
rest of the list, without ever writing an op whose inputs did not land.
"""
import copy
import json

import pytest

from fake_api import FakeGrampsWeb, Resp
from gwt_apply.cli import main

R = "ruling-0001"


@pytest.fixture
def fake():
    f = FakeGrampsWeb()
    f.add("people", {"handle": "anna", "gramps_id": "I0001", "gender": 0,
                     "primary_name": {"first_name": "Anna", "surname_list": [{"surname": "Example", "primary": True}]}})
    f.add("people", {"handle": "bruno", "gramps_id": "I0002", "gender": 1,
                     "primary_name": {"first_name": "Bruno", "surname_list": [{"surname": "Example", "primary": True}]}})
    return f


@pytest.fixture(autouse=True)
def quiet(monkeypatch, fake, tmp_path):
    import gwt_apply.client as clientmod
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(clientmod.requests, "Session", lambda: fake)
    monkeypatch.setattr(clientmod.time, "sleep", lambda s: None)
    for k, v in {"GWT_URL": "https://gw.example", "GWT_USERNAME": "u", "GWT_PASSWORD": "pw", "GWT_TREE": "tree-test"}.items():
        monkeypatch.setenv(k, v)


def stale_after_put(fake, reads):
    """The PUT to anna lands, and the next `reads` GETs of her answer with the object as it was before."""
    real, state = fake.request, {"before": None, "stale": 0}

    def request(method, url, **kw):
        if method == "PUT" and url.endswith("/api/people/anna"):
            state["before"] = copy.deepcopy(fake.store["people"]["anna"])
            out = real(method, url, **kw)
            state["stale"] = reads
            return out
        if method == "GET" and url.endswith("/api/people/anna") and state["stale"] > 0:
            state["stale"] -= 1
            return Resp(200, copy.deepcopy(state["before"]))
        return real(method, url, **kw)
    fake.request = request
    return state


def change_list(tmp_path, ops):
    p = tmp_path / "changes.jsonl"
    p.write_text("\n".join(json.dumps(o) for o in ops) + "\n")
    return str(p)


FAILING = {"op": "update_person", "key": "falla", "ruling": R, "person": "I0001", "set": {"first_name": "Anna Maria"}}
OTHER = {"op": "update_person", "key": "otro", "ruling": R, "person": "I0002", "set": {"first_name": "Bruno Jose"}}
NEEDS = {"op": "update_person", "key": "depende", "ruling": R, "person": "key:falla", "set": {"private": True}}


def test_an_error_no_longer_costs_the_rest_of_the_list(fake, tmp_path, capsys):
    stale_after_put(fake, 1000)
    code = main([change_list(tmp_path, [FAILING, OTHER]), "--apply", "--retry-wait", "0", "--continue-on-error"])
    out = capsys.readouterr().out
    assert code == 1, out  # the run still ends badly: an op failed
    assert "1 done, 0 skip, 0 conflict, 1 error" in out
    assert fake.store["people"]["bruno"]["primary_name"]["first_name"] == "Bruno Jose"  # the other op went on


def test_an_op_that_names_the_failed_one_is_held_back_not_written_blind(fake, tmp_path, capsys):
    stale_after_put(fake, 1000)
    code = main([change_list(tmp_path, [FAILING, NEEDS, OTHER]), "--apply", "--retry-wait", "0",
                 "--continue-on-error"])
    out = capsys.readouterr().out
    assert code == 1, out
    assert "not run: needs key:falla, which did not land" in out
    assert fake.store["people"]["bruno"]["primary_name"]["first_name"] == "Bruno Jose"
    assert fake.store["people"]["anna"].get("private") in (False, None)  # the dependent op was not written


def test_without_the_flag_the_run_still_stops_at_the_first_error(fake, tmp_path, capsys):
    stale_after_put(fake, 1000)
    code = main([change_list(tmp_path, [FAILING, OTHER]), "--apply", "--retry-wait", "0"])
    out = capsys.readouterr().out
    assert code == 1, out
    assert "1 not run" in out
    assert fake.store["people"]["bruno"]["primary_name"]["first_name"] == "Bruno"


def test_a_conflict_still_stops_the_run(fake, tmp_path, capsys):
    ops = [{"op": "update_person", "key": "choca", "ruling": R, "person": "I9999", "set": {"private": True}}, OTHER]
    code = main([change_list(tmp_path, ops), "--apply", "--retry-wait", "0", "--continue-on-error"])
    out = capsys.readouterr().out
    assert code == 1, out
    assert "1 conflict" in out and "1 not run" in out
    assert fake.store["people"]["bruno"]["primary_name"]["first_name"] == "Bruno"


def test_the_flag_needs_apply_and_does_not_mix_with_the_wider_one(fake, tmp_path, capsys):
    p = change_list(tmp_path, [OTHER])
    for argv in ([p, "--continue-on-error"],
                 [p, "--apply", "--continue-on-error", "--continue-on-conflict"],
                 [p, "--apply", "--continue-on-error", "--until-done"]):
        with pytest.raises(SystemExit) as out:
            main(argv)
        assert out.value.code == 2


def test_the_undo_never_reverts_a_later_op_that_was_confirmed(fake, tmp_path, capsys):
    # op1 fails on a readback that never confirms, op2 writes the same object and is confirmed, and the object
    # changes afterwards: the copy op1 would put back is the one read before op2's write, so undoing it would revert
    # a confirmed op while it still says done. The failed op says it is left alone instead.
    state = stale_after_put(fake, 1000)
    second = {"op": "update_person", "key": "segundo", "ruling": R, "person": "I0001", "set": {"private": True}}
    real = fake.request

    def request(method, url, **kw):
        out = real(method, url, **kw)
        if method == "PUT" and url.endswith("/api/people/anna") and fake.store["people"]["anna"].get("private") is True:
            # the server keeps something of its own after the confirmed write: a third state, which is what would
            # tempt the undo into putting the copy back
            fake.store["people"]["anna"]["primary_name"]["suffix"] = "the server's own"
        return out
    fake.request = request
    code = main([change_list(tmp_path, [FAILING, second]), "--apply", "--retry-wait", "0",
                 "--continue-on-error"])
    out = capsys.readouterr().out
    assert code == 1, out
    assert "is left as it is: a later op wrote it and was confirmed" in out
    assert fake.store["people"]["anna"].get("private") is True  # the confirmed op survives
    assert state["stale"] >= 0
