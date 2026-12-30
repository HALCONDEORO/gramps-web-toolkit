"""audit: the views of a folder that repeat one already in it."""
import json

from gwt_fetch import audit, cli


def _view(path, ink=b"\x00" * 64):
    """A file that looks like a view from the outside: the command reads bytes, not pictures."""
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + ink)
    return path


def test_the_same_bytes_are_a_repeat(tmp_path):
    first = _view(tmp_path / "0001_view.png")
    (tmp_path / "0002_view.png").write_bytes(first.read_bytes())
    assert audit.duplicates(tmp_path) == [("0002_view.png", "0001_view.png")]


def test_two_pages_that_differ_by_one_byte_are_not_a_repeat(tmp_path):
    _view(tmp_path / "0001_view.png", b"\x00" * 64)
    _view(tmp_path / "0002_view.png", b"\x00" * 63 + b"\x01")
    assert audit.duplicates(tmp_path) == []


def test_a_file_that_is_not_a_view_is_left_alone(tmp_path):
    _view(tmp_path / "0001_view.png")
    (tmp_path / "notes.txt").write_text("not a view")
    (tmp_path / "empty.png").write_bytes(b"")
    assert [path.name for path in audit.views(tmp_path)] == ["0001_view.png"]


def test_the_command_names_the_repeat_and_exits_1(tmp_path, capsys):
    first = _view(tmp_path / "0001_view.png")
    (tmp_path / "0002_view.png").write_bytes(first.read_bytes())
    assert cli.main(["duplicates", "--dir", str(tmp_path)]) == 1
    out = capsys.readouterr()
    assert "view\tsame_as" in out.out
    assert "0002_view.png\t0001_view.png" in out.out


def test_a_clean_folder_exits_0(tmp_path, capsys):
    _view(tmp_path / "0001_view.png")
    assert cli.main(["duplicates", "--dir", str(tmp_path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["duplicates"] == []


def test_a_missing_folder_is_an_error(tmp_path, capsys):
    assert cli.main(["duplicates", "--dir", str(tmp_path / "nope")]) == 2
    assert "no such folder" in capsys.readouterr().err
