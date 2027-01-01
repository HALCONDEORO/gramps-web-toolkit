"""A name comes back with the fields the server fills in; that is not a lost write.

The real shape, taken from a run against a real tree: an `add_alternate_name` op sent three fields (`first_name`,
`surname_list` with one surname, `type`) and the server answered with the whole person, the new name carrying nine
more fields at their defaults. The readback compared the name as written with the name as stored, called it a
difference, and reported `PUT succeeded but readback differs` over a write that had landed: the run stopped there
and fifteen ops were left unrun.
"""
import copy
import json

import pytest

from fake_api import FakeGrampsWeb, Resp
from gwt_apply.cli import main

R = "ruling-0001"


def materialised(name):
    """The name as the server stores it: every field it fills in, and the surname with its own three."""
    out = {"call": "", "citation_list": [], "date": {"calendar": 0, "dateval": [0, 0, 0, False], "format": None,
                                                     "modifier": 0, "newyear": 0, "quality": 0, "sortval": 0,
                                                     "text": "", "year": 0},
           "display_as": 0, "famnick": "", "group_as": "", "nick": "", "note_list": [], "private": False,
           "sort_as": 0, "suffix": "", "title": ""}
    out.update(copy.deepcopy(name))
    out["surname_list"] = [{"connector": "", "origintype": "", "prefix": "", "primary": True, **s}
                           for s in out.get("surname_list") or []]
    return out


@pytest.fixture
def fake():
    f = FakeGrampsWeb()
    f.add("people", {"handle": "persona", "gramps_id": "I0007", "gender": 1,
                     "primary_name": {"first_name": "Michel", "surname_list": [{"surname": "Plantin", "primary": True}]},
                     "alternate_names": []})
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


def server_fills_defaults(fake):
    """Every name the server stores comes back with its defaults, as the real one does."""
    real = fake.request

    def request(method, url, **kw):
        out = real(method, url, **kw)
        if method == "PUT" and "/api/people/" in url:
            stored = fake.store["people"]["persona"]
            stored["alternate_names"] = [materialised(n) for n in stored.get("alternate_names") or []]
        return out
    fake.request = request


def change_list(tmp_path):
    op = {"op": "add_alternate_name", "key": "alt", "ruling": R, "target": {"person": "I0007"},
          "first_name": "Michel", "surnames": [{"surname": "Plantain"}], "type": "Also Known As"}
    p = tmp_path / "changes.jsonl"
    p.write_text(json.dumps(op) + "\n")
    return str(p)


def test_a_name_that_comes_back_with_the_server_defaults_is_not_a_lost_write(fake, tmp_path, capsys):
    server_fills_defaults(fake)
    code = main([change_list(tmp_path), "--apply", "--retry-wait", "0"])
    out = capsys.readouterr().out
    assert code == 0, out
    assert "readback differs" not in out
    assert "1 done, 0 skip, 0 conflict, 0 error" in out
    assert fake.store["people"]["persona"]["alternate_names"][0]["surname_list"][0]["surname"] == "Plantain"


def test_a_name_that_really_differs_still_differs():
    # the defaults are filled in, not ignored: another surname is still another name
    from gwt_apply.client import Client
    a = Client._update_state({"alternate_names": [{"first_name": "Michel", "surname_list": [{"surname": "Plantain"}]}]})
    b = Client._update_state({"alternate_names": [{"first_name": "Michel", "surname_list": [{"surname": "Otra"}]}]})
    assert a != b


def test_a_field_the_server_would_swallow_is_not_a_default():
    # the defaults are filled in, not ignored: a value that is not the default must still be a difference, or the
    # comparison would bless a write that lost it
    from gwt_apply.client import Client
    assert Client._update_state({"alternate_names": [{"suffix": "Jr"}]}) != Client._update_state({"alternate_names": [{}]})
    assert Client._update_state({"alternate_names": [{"private": True}]}) != Client._update_state({"alternate_names": [{}]})
    assert Client._update_state({"alternate_names": [{"call": "Michel"}]}) != Client._update_state({"alternate_names": [{}]})
    assert Client._update_state({"alternate_names": [{"surname_list": [{"connector": "y"}]}]}) != \
        Client._update_state({"alternate_names": [{"surname_list": [{}]}]})
