"""An op that writes and then ends unconfirmed puts its object back, but only when the tree really diverged.

A readback that still shows the preimage may be a stale read: that is what `--reloop` is for, and undoing it would
lose a good write. An object in a third state is a write that landed and left the tree changed without the op being
able to say so: that one goes back to the preimage the run read before its PUT.
"""
import copy
import json

import pytest

from fake_api import FakeGrampsWeb, Resp
from gwt_apply.cli import main

R = "ruling-0001"
OP = {"op": "update_person", "key": "u-anna", "ruling": R, "person": "I0001", "set": {"first_name": "Anna Maria"}}


@pytest.fixture
def fake():
    f = FakeGrampsWeb()
    f.add("people", {"handle": "anna", "gender": 0,
                     "primary_name": {"first_name": "Anna", "surname_list": [{"surname": "Example", "primary": True}]}})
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


def diverge_after_put(fake, refuse_undo=False):
    """The PUT lands, but the server keeps a third state (something of its own, which the run never wrote), so the
    readback differs from both the preimage and the intended body. `refuse_undo` makes the restoring PUT fail."""
    real, state = fake.request, {"puts": 0}

    def request(method, url, **kw):
        if method == "PUT" and url.endswith("/api/people/anna"):
            state["puts"] += 1
            if state["puts"] > 1 and refuse_undo:
                return Resp(500, {"error": "no"})
            out = real(method, url, **kw)
            if state["puts"] == 1:
                fake.store["people"]["anna"]["primary_name"]["suffix"] = "the server's own"
            return out
        return real(method, url, **kw)
    fake.request = request
    return state


def stale_after_put(fake, reads):
    """The PUT lands, and the next `reads` GETs answer with the object as it was before: a slow readback."""
    real, state = fake.request, {"before": None, "stale": 0, "puts": 0}

    def request(method, url, **kw):
        if method == "PUT" and url.endswith("/api/people/anna"):
            state["puts"] += 1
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


def change_list(tmp_path):
    p = tmp_path / "changes.jsonl"
    p.write_text(json.dumps(OP) + "\n")
    return str(p)


def test_a_write_that_lands_and_diverges_puts_the_object_back(fake, tmp_path, capsys):
    state = diverge_after_put(fake)
    code = main([change_list(tmp_path), "--apply", "--retry-wait", "0"])
    out = capsys.readouterr().out
    assert code == 1, out
    assert "undo: Person anna put back as it was" in out
    assert state["puts"] == 2  # the write, and the PUT that puts it back
    assert fake.store["people"]["anna"]["primary_name"]["first_name"] == "Anna"
    assert "suffix" not in fake.store["people"]["anna"]["primary_name"]


def test_a_readback_that_still_shows_the_preimage_is_not_undone(fake, tmp_path, capsys):
    # a stale read is not a divergence: --reloop exists for this, and undoing it would lose a good write
    state = stale_after_put(fake, 1000)
    code = main([change_list(tmp_path), "--apply", "--retry-wait", "0"])
    out = capsys.readouterr().out
    assert code == 1, out
    assert "undo: Person anna is still as it was; nothing to undo" in out
    assert state["puts"] == 1


def test_an_undo_that_fails_says_so_instead_of_going_quiet(fake, tmp_path, capsys):
    state = diverge_after_put(fake, refuse_undo=True)
    code = main([change_list(tmp_path), "--apply", "--retry-wait", "0"])
    out = capsys.readouterr().out
    assert code == 1, out
    assert "could NOT be put back" in out and "check it by hand" in out
    assert state["puts"] == 2
