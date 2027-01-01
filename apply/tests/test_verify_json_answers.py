"""The three answers of `--verify` in `--json`: in the tree, not in the tree, and the tree did not answer.

The human VERIFY line already says which of the three it is. A script reading the JSON got `status` only, and
`error` there reads like a `no`: the op may be in the tree and the run could not see it. Each row now carries
`in_tree` (true, false, or null when the tree did not answer), so a script never turns an unanswered read into a no.
"""
import json

import pytest

from fake_api import FakeGrampsWeb, Resp
from gwt_apply.cli import main

R = "ruling-0001"
OP = {"op": "update_person", "key": "u-anna", "ruling": R, "person": "I0001", "set": {"first_name": "Anna Maria"}}
OTHER = {"op": "update_person", "key": "u-bea", "ruling": R, "person": "I0002", "set": {"first_name": "Bea"}}


@pytest.fixture
def fake():
    f = FakeGrampsWeb()
    f.add("people", {"handle": "anna", "gramps_id": "I0001", "gender": 0,
                     "primary_name": {"first_name": "Anna", "surname_list": [{"surname": "Example", "primary": True}]}})
    f.add("people", {"handle": "bea", "gramps_id": "I0002", "gender": 0,
                     "primary_name": {"first_name": "Bea", "surname_list": [{"surname": "Example", "primary": True}]}})
    return f


@pytest.fixture(autouse=True)
def quiet(monkeypatch, fake, tmp_path):
    import gwt_apply.client as clientmod
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(clientmod.requests, "Session", lambda: fake)
    monkeypatch.setattr(clientmod.time, "sleep", lambda s: None)
    for k, v in {"GWT_URL": "https://gw.example", "GWT_USERNAME": "u", "GWT_PASSWORD": "pw",
                 "GWT_TREE": "tree-test"}.items():
        monkeypatch.setenv(k, v)


def change_list(tmp_path, *ops):
    p = tmp_path / "changes.jsonl"
    p.write_text("".join(json.dumps(o) + "\n" for o in ops))
    return str(p)


def rows(tmp_path):
    return json.loads((tmp_path / "report.json").read_text())


def test_an_unanswered_read_is_null_not_a_no(fake, tmp_path):
    real = fake.request

    def request(method, url, **kw):
        if method == "GET" and url.endswith("/api/people/anna"):
            return Resp(503, {"error": "busy"})
        return real(method, url, **kw)
    fake.request = request
    code = main([change_list(tmp_path, OP), "--verify", "--json", str(tmp_path / "report.json"),
                 "--retry-wait", "0"])
    assert code == 1
    (row,) = rows(tmp_path)
    assert row["status"] == "error" and row["in_tree"] is None


def test_an_op_the_tree_has_is_true(fake, tmp_path):
    fake.store["people"]["anna"]["primary_name"]["first_name"] = "Anna Maria"
    code = main([change_list(tmp_path, OP), "--verify", "--json", str(tmp_path / "report.json"),
                 "--retry-wait", "0"])
    assert code == 0
    (row,) = rows(tmp_path)
    assert row["status"] == "skip" and row["in_tree"] is True


def test_an_op_the_tree_does_not_have_is_false(fake, tmp_path):
    code = main([change_list(tmp_path, OP), "--verify", "--json", str(tmp_path / "report.json"),
                 "--retry-wait", "0"])
    assert code == 1
    (row,) = rows(tmp_path)
    assert row["status"] == "done" and row["in_tree"] is False


def test_an_op_the_run_never_reached_is_null(fake, tmp_path):
    real = fake.request

    def request(method, url, **kw):
        if method == "GET" and url.endswith("/api/people/anna"):
            return Resp(503, {"error": "busy"})
        return real(method, url, **kw)
    fake.request = request
    code = main([change_list(tmp_path, OP, OTHER), "--verify", "--json", str(tmp_path / "report.json"),
                 "--retry-wait", "0"])
    assert code == 1
    first, second = rows(tmp_path)
    assert first["status"] == "error" and first["in_tree"] is None
    assert second["status"] == "not run" and second["in_tree"] is None


def test_a_run_that_is_not_a_verify_carries_no_answer_key(fake, tmp_path):
    code = main([change_list(tmp_path, OP), "--json", str(tmp_path / "report.json")])
    assert code == 0
    (row,) = rows(tmp_path)
    assert "in_tree" not in row
