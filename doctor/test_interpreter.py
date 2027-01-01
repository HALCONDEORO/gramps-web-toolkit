"""The doctor says when the installed scripts point at an interpreter that no longer exists.

What a rebuild of the environment leaves behind: `.venv/bin/python` still points at the old Python, every `gwt-*`
dies with `bad interpreter`, and each reader rebuilds their own venv by hand. The check reads the shebang of the
installed scripts (files, no subprocess) and prints the recipe.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gwt_install_doctor as d  # noqa: E402


def venv(tmp_path, monkeypatch, script_body, name="gwt-check"):
    base = tmp_path / "venv"
    bin_dir = base / "bin"
    bin_dir.mkdir(parents=True)
    (bin_dir / name).write_text(script_body, encoding="utf-8")
    monkeypatch.setattr(sys, "prefix", str(base))
    monkeypatch.setattr(sys, "base_prefix", str(tmp_path / "system-python"))
    monkeypatch.setattr(sys, "platform", "linux")
    return base, bin_dir


def test_a_script_whose_interpreter_is_gone_is_an_error_with_the_recipe(tmp_path, monkeypatch):
    base, bin_dir = venv(tmp_path, monkeypatch, "#!/old/cpython-3.15/bin/python\nprint('x')\n")
    rep = d.check_interpreter({"gwt-check": "gwt_check.cli:main"})
    assert rep["in_venv"] is True and rep["checked"] == 1
    assert len(rep["issues"]) == 1
    issue = rep["issues"][0]
    assert issue["level"] == "error" and issue["code"] == "bad-interpreter"
    assert "/old/cpython-3.15/bin/python" in issue["message"]
    assert "bad interpreter" in issue["message"]
    assert "python -m venv --clear" in issue["message"]  # plain `venv` does not repair a directory that is there


def test_many_scripts_on_one_missing_interpreter_are_one_line(tmp_path, monkeypatch):
    base, bin_dir = venv(tmp_path, monkeypatch, "#!/old/python\n")
    for i in range(7):
        (bin_dir / f"gwt-{i}").write_text("#!/old/python\n", encoding="utf-8")
    scripts = {f"gwt-{i}": f"m{i}:main" for i in range(7)} | {"gwt-check": "m:main"}
    rep = d.check_interpreter(scripts)
    assert rep["checked"] == 8 and len(rep["issues"]) == 1  # one line, not one per script
    assert "8 installed script(s)" in rep["issues"][0]["message"]
    assert "and 3 more" in rep["issues"][0]["message"]
    assert rep["dead"] == {"/old/python": sorted(scripts)}


def test_a_script_whose_interpreter_exists_is_fine(tmp_path, monkeypatch):
    base, bin_dir = venv(tmp_path, monkeypatch, f"#!{sys.executable}\nprint('x')\n")
    rep = d.check_interpreter({"gwt-check": "gwt_check.cli:main"})
    assert rep["checked"] == 1 and rep["issues"] == []


def test_outside_a_venv_there_is_nothing_to_check_and_it_says_so(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "prefix", str(tmp_path / "system"))
    monkeypatch.setattr(sys, "base_prefix", str(tmp_path / "system"))
    rep = d.check_interpreter({"gwt-check": "gwt_check.cli:main"})
    assert rep["in_venv"] is False and rep["issues"] == [] and "nothing to check" in rep["note"]


def test_a_script_without_a_shebang_is_skipped(tmp_path, monkeypatch):
    base, bin_dir = venv(tmp_path, monkeypatch, "not a python script\n")
    rep = d.check_interpreter({"gwt-check": "gwt_check.cli:main"})
    assert rep["checked"] == 0 and rep["issues"] == []


def test_a_venv_with_no_scripts_says_there_is_nothing_to_check(tmp_path, monkeypatch):
    base = tmp_path / "venv"
    (base / "bin").mkdir(parents=True)
    monkeypatch.setattr(sys, "prefix", str(base))
    monkeypatch.setattr(sys, "base_prefix", str(tmp_path / "system"))
    monkeypatch.setattr(sys, "platform", "linux")
    root = tmp_path / "root"
    root.mkdir()
    (root / "pyproject.toml").write_text(
        '[project]\nname = "x"\nversion = "1"\n[project.scripts]\ngwt-check = "gwt_check.cli:main"\n',
        encoding="utf-8")
    out = d.render_human(d.diagnose(root))
    assert "no gwt scripts installed here, nothing to check" in out
    assert "all point at a live interpreter" not in out


def test_the_human_line_says_whether_the_scripts_point_at_a_live_interpreter(tmp_path, monkeypatch):
    root = tmp_path / "root"
    root.mkdir()
    (root / "pyproject.toml").write_text(
        '[project]\nname = "x"\nversion = "1"\n[project.scripts]\ngwt-check = "gwt_check.cli:main"\n',
        encoding="utf-8")
    venv(tmp_path, monkeypatch, "#!/old/python\n")
    out = d.render_human(d.diagnose(root))
    assert "1 script(s) checked, 1 missing interpreter(s), see the error above" in out
    (tmp_path / "venv" / "bin" / "gwt-check").write_text(f"#!{sys.executable}\n", encoding="utf-8")
    out = d.render_human(d.diagnose(root))
    assert "1 script(s) checked, all point at a live interpreter" in out
    assert "bad interpreter" not in out


def test_the_report_carries_the_interpreter_check(tmp_path, monkeypatch):
    root = tmp_path / "root"
    root.mkdir()
    (root / "pyproject.toml").write_text(
        '[project]\nname = "x"\nversion = "1"\n[project.scripts]\ngwt-check = "gwt_check.cli:main"\n',
        encoding="utf-8")
    venv(tmp_path, monkeypatch, "#!/old/python\n")
    rep = d.diagnose(root)
    assert rep["interpreter"]["in_venv"] is True
    assert any(i["code"] == "bad-interpreter" for i in rep["packaging"])
    assert rep["ok"] is False
