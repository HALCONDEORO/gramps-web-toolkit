"""audit: the views of a folder that repeat one already in it."""
import json

from gwt_fetch import audit, cli


def _view(path, ink=b"\x00" * 64):
    """A file that looks like a view from the outside: the command reads bytes, not pictures."""
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + ink)
    return path


def _page(path, lines=12, dot=None):
    """A page of invented lines, so a folder can be built with soft, faint and clean views."""
    from PIL import Image, ImageDraw
    im = Image.new("L", (300, 400), 255)
    draw = ImageDraw.Draw(im)
    for i in range(lines):
        y = 30 + i * 28
        draw.rectangle([30, y, 270, y + 8], fill=0)
    if dot is not None:
        draw.rectangle([dot, dot, dot + 20, dot + 20], fill=0)
    im.save(path)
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


def _folder_with_problems(tmp_path):
    folder = tmp_path / "reg"
    folder.mkdir()
    for number, lines in ((1, 4), (2, 9), (3, 15), (5, 6)):
        _page(folder / f"{number:04d}_view.png", lines=lines, dot=40 + number)
    (folder / "0005b_view.png").write_bytes((folder / "0005_view.png").read_bytes())  # the same bytes
    (folder / "0006_view.jpg").write_bytes(b"<html>refused</html>")  # a refusal saved as an image
    (folder / "refusal.html").write_bytes(b"<html>blocked</html>")  # a refusal saved beside the views
    return folder


def test_a_folder_is_summed_up_in_five_rows(tmp_path, capsys):
    folder = _folder_with_problems(tmp_path)
    assert cli.main(["folder-report", "--dir", str(folder), "--json"]) == 1
    got = json.loads(capsys.readouterr().out)["report"]
    assert got["views"]["count"] == 6
    assert got["refusals"]["count"] == 2
    assert "0006_view.jpg" in got["refusals"]["detail"] and "refusal.html" in got["refusals"]["detail"]
    assert got["holes"]["count"] == 1 and got["holes"]["detail"] == "4-4"
    assert got["duplicates"]["count"] == 1
    assert got["flagged"]["count"] == 0


def test_a_clean_folder_report_exits_0(tmp_path, capsys):
    folder = tmp_path / "clean"
    folder.mkdir()
    for number, lines in ((1, 4), (2, 9), (3, 15)):
        _page(folder / f"{number:04d}_view.png", lines=lines, dot=40 + number)
    assert cli.main(["folder-report", "--dir", str(folder)]) == 0
    assert "views\t3" in capsys.readouterr().out


def _sweep(tmp_path, name, pages):
    folder = tmp_path / name
    folder.mkdir()
    for number, lines in pages.items():
        _page(folder / f"{number:04d}_view.png", lines=lines, dot=40 + number)
    return folder


def test_two_sweeps_are_compared_by_number_and_by_bytes(tmp_path, capsys):
    first = _sweep(tmp_path, "first", {1: 4, 2: 9, 3: 15})
    second = _sweep(tmp_path, "second", {2: 4, 3: 15, 4: 7})  # 1 dropped, 4 added, 2 downloaded again differently
    assert cli.main(["folder-diff", str(first), str(second)]) == 1
    out = capsys.readouterr().out
    assert "removed\t0001_view.png" in out
    assert "added\t0004_view.png" in out
    assert "changed\t0002_view.png" in out and "0003_view.png" not in out


def test_two_identical_sweeps_exit_0(tmp_path, capsys):
    first = _sweep(tmp_path, "first", {1: 4, 2: 9})
    second = _sweep(tmp_path, "second", {1: 4, 2: 9})
    assert cli.main(["folder-diff", str(first), str(second), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["changes"] == []


def test_a_folder_that_is_not_there_is_an_error(tmp_path, capsys):
    first = _sweep(tmp_path, "first", {1: 4})
    assert cli.main(["folder-diff", str(first), str(tmp_path / "gone")]) == 2
    assert "no such folder" in capsys.readouterr().err
