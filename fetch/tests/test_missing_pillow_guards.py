"""Without Pillow, the commands that read a page stop and say so instead of answering quietly.

Three of them answered anyway. `quality` and `pxline` recorded every file as `unreadable` and exited 0, which
reads as "these pages cannot be measured" rather than "this machine cannot measure them". `replay` said two
pieces were different pictures, and `viewmap` said a challenge was a view, because a missing import came back
as `False`. A wrong answer with exit 0 is worse than a stop.
"""
from __future__ import annotations

import sys

import pytest

from gwt_fetch import cli, pxline, replay, viewmap
from gwt_fetch.locate import Unreadable

from PIL import Image, ImageDraw  # noqa: E402


def _page(tmp_path, name="0001.png", *, lines=6, band=12, pitch=60, width=400):
    height = pitch * lines
    im = Image.new("L", (width, height), 240)
    d = ImageDraw.Draw(im)
    for i in range(lines):
        y = i * pitch + (pitch - band) // 2
        d.rectangle([20, y, width - 20, y + band], fill=20)
    path = tmp_path / name
    im.save(path)
    return path


@pytest.fixture()
def folder(tmp_path):
    _page(tmp_path)
    (tmp_path / "refusal.jpg").write_bytes(b"<html>not an image</html>")
    return tmp_path


@pytest.fixture()
def no_pillow(monkeypatch):
    monkeypatch.setitem(sys.modules, "PIL", None)


# pxline ---------------------------------------------------------------------------------------------------


def test_pxline_stops_without_pillow(folder, no_pillow):
    with pytest.raises(Unreadable, match="needs Pillow"):
        pxline.rows(folder)


def test_the_pxline_command_says_so_and_exits_2(folder, no_pillow, capsys):
    assert cli.main(["pxline", "--folder", str(folder)]) == 2
    err = capsys.readouterr().err
    assert "needs Pillow" in err
    assert "gramps-web-toolkit[crop]" in err


def test_a_refusal_body_is_still_only_unreadable(folder):
    """The other way round: with Pillow present, a file that is not an image is a row, not a stop."""
    by_name = {row["file"]: row for row in pxline.rows(folder)}
    assert by_name["refusal.jpg"]["verdict"] == "unreadable"
    assert by_name["0001.png"]["verdict"] != "unreadable"
    assert int(by_name["0001.png"]["lines"]) > 0


# replay ---------------------------------------------------------------------------------------------------


def test_replay_stops_without_pillow(no_pillow):
    with pytest.raises(Unreadable, match="needs Pillow"):
        replay.same_pixels(b"a", b"b")


def test_two_pieces_that_cannot_be_opened_are_not_called_different(tmp_path):
    """With Pillow, bytes that are not images are not a comparison: that answer is still False, not a raise."""
    assert replay.same_pixels(b"a", b"b") is False


# viewmap --------------------------------------------------------------------------------------------------


@pytest.fixture()
def challenge(tmp_path):
    """A tiny square light image, which is what the anti-bot challenge looks like. Written before any patch."""
    tiny = tmp_path / "challenge.png"
    Image.new("L", (8, 8), 250).save(tiny)
    return tiny


def test_viewmap_stops_without_pillow(challenge, no_pillow):
    with pytest.raises(Unreadable, match="needs Pillow"):
        viewmap._is_challenge_image(challenge)


def test_a_challenge_is_still_a_challenge(challenge):
    assert viewmap._is_challenge_image(challenge) is True
