"""--verify answers three things, not two: in the tree, not in the tree, and the tree did not answer.

A read that fails is not a "no": the list may well be in the tree and the run could not see it. Saying which of the
two it is, is the difference between a fact and a guess, and the writer asking whether a list landed needs the fact.
"""
import json

import pytest

from fake_api import FakeGrampsWeb, Resp
from gwt_apply.cli import main

R = "ruling-0001"
OP = {"op": "update_person", "key": "u-anna", "ruling": R, "person": "I0001", "set": {"first_name": "Anna Maria"}}


@pytest.fixture
def fake():
    f = FakeGrampsWeb()
    f.add("people", {"handle": "anna", "gramps_id": "I0001", "gender": 0,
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


def change_list(tmp_path):
    p = tmp_path / "changes.jsonl"
    p.write_text(json.dumps(OP) + "\n")
    return str(p)


def test_a_read_that_fails_says_the_tree_did_not_answer(fake, tmp_path, capsys):
    real = fake.request

    def request(method, url, **kw):
        if method == "GET" and url.endswith("/api/people/anna"):
            return Resp(503, {"error": "busy"})
        return real(method, url, **kw)
    fake.request = request
    code = main([change_list(tmp_path), "--verify", "--retry-wait", "0"])
    out = capsys.readouterr().out
    assert code == 1, out
    assert "ended in error, so the tree did not answer" in out
    assert "the answer is unknown rather than no" in out


def test_an_op_in_the_tree_still_reads_as_in_the_tree(fake, tmp_path, capsys):
    real = fake.request
    fake.store["people"]["anna"]["primary_name"]["first_name"] = "Anna Maria"  # the tree already has it
    code = main([change_list(tmp_path), "--verify", "--retry-wait", "0"])
    out = capsys.readouterr().out
    assert code == 0, out
    assert "VERIFY: 1 of 1 op(s) in the tree" in out
    assert "ended in error" not in out
