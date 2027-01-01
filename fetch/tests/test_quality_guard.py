"""quality --guard: a lane rereads the views that came back blank or soft instead of moving on."""
import pytest

from gwt_fetch import cli

PIL = pytest.importorskip("PIL")


def _page(tmp_path, name, *, lines=40, blur=0.0, size=(1240, 1754)):
    from PIL import Image, ImageDraw, ImageFilter

    im = Image.new("L", size, 255)
    d = ImageDraw.Draw(im)
    for i in range(lines):
        y = 120 + i * 34
        d.rectangle([100, y, 1140, y + 8], fill=0)
    if blur:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    path = tmp_path / name
    im.save(path)
    return path


def _folder(tmp_path, pages, name="reg"):
    folder = tmp_path / name
    folder.mkdir(exist_ok=True)
    for page in pages:
        (folder / page.name).write_bytes(page.read_bytes())
    return folder


def test_a_folder_of_readable_pages_passes_the_guard(tmp_path, capsys):
    folder = _folder(tmp_path, [_page(tmp_path, "0001.jpg"), _page(tmp_path, "0002.jpg")])
    assert cli.main(["quality", "--folder", str(folder), "--guard"]) == 0
    assert "to read again" not in capsys.readouterr().err


def test_a_blank_view_stops_the_run_and_is_named(tmp_path, capsys):
    folder = _folder(tmp_path, [_page(tmp_path, "0001.jpg"), _page(tmp_path, "0002.jpg", lines=0)])
    assert cli.main(["quality", "--folder", str(folder), "--guard"]) == 1
    err = capsys.readouterr().err
    assert "read this view again: 0002.jpg (blank)" in err
    assert "1 view(s) to read again" in err


def test_a_soft_view_stops_the_run_and_is_named(tmp_path, capsys):
    folder = _folder(tmp_path, [_page(tmp_path, "0001.jpg"), _page(tmp_path, "0002.jpg", blur=6.0)])
    assert cli.main(["quality", "--folder", str(folder), "--guard"]) == 1
    assert "read this view again: 0002.jpg" in capsys.readouterr().err


def test_the_flags_the_guard_watches_can_be_chosen(tmp_path, capsys):
    folder = _folder(tmp_path, [_page(tmp_path, "0001.jpg"), _page(tmp_path, "0002.jpg", lines=0)])
    assert cli.main(["quality", "--folder", str(folder), "--guard", "soft"]) == 0
    assert cli.main(["quality", "--folder", str(folder), "--guard", "blank"]) == 1


def test_without_the_guard_the_exit_code_does_not_change(tmp_path):
    folder = _folder(tmp_path, [_page(tmp_path, "0001.jpg", lines=0)])
    assert cli.main(["quality", "--folder", str(folder)]) == 0


def test_the_guard_does_not_go_with_a_folder_report(tmp_path, capsys):
    folder = _folder(tmp_path, [_page(tmp_path, "0001.jpg")])
    assert cli.main(["quality", "--folder", str(folder), "--report", "--guard"]) == 2
    assert "one folder" in capsys.readouterr().err
