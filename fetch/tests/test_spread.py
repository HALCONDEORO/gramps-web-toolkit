"""spread: the two halves of one opening, joined at the fold instead of stacked at a seam."""
import pytest

from gwt_fetch import cli, mosaic

PIL = pytest.importorskip("PIL")
from PIL import Image, ImageDraw  # noqa: E402


def _half(tmp_path, name, *, gutter=0, width=200, height=120, side="right"):
    """One half of an opening, with a rule of ink and, if asked, the gutter strip on its inner side.

    The strip is the one both halves carry: on the left half it runs along the right edge, on the right half
    along the left edge, and finding it is what a fold is."""
    im = Image.new("L", (width, height), 235)
    d = ImageDraw.Draw(im)
    d.rectangle([10, 20, 40, 100], fill=30)  # la escritura de esta mitad, lejos del pliegue
    if gutter:
        start = width - gutter if side == "right" else 0
        for i in range(gutter):  # una raya por columna: el trozo que las dos mitades comparten
            d.line([start + i, 0, start + i, height - 1], fill=60 + (i * 3))
    path = tmp_path / name
    im.save(path)
    return path


def _run(tmp_path, *extra, out=None):
    args = type("A", (), {"left": str(tmp_path / "left.png"), "right": str(tmp_path / "right.png"),
                          "fold": None, "out": str(out) if out else None, "dry_run": False})()
    for flag in extra:
        setattr(args, flag[0], flag[1])
    return mosaic.spread(args)


def test_two_halves_that_share_nothing_butt_at_the_fold(tmp_path):
    _half(tmp_path, "left.png")
    _half(tmp_path, "right.png")
    out = tmp_path / "opening.png"
    assert _run(tmp_path, ("fold", 0), out=out) == 0
    with Image.open(out) as im:
        assert im.size == (400, 120)


def test_the_strip_both_halves_carry_is_found_and_joined_once(tmp_path):
    """Las dos mitades traen el mismo trozo de margen interior: se pega una vez, no dos."""
    _half(tmp_path, "left.png", gutter=20)
    _half(tmp_path, "right.png", gutter=20, side="left")
    with Image.open(tmp_path / "left.png") as one, Image.open(tmp_path / "right.png") as two:
        fold = mosaic.detect_fold(one.convert("L"), two.convert("L"))
    assert fold == pytest.approx(20, abs=2)
    out = tmp_path / "opening.png"
    assert _run(tmp_path, out=out) == 0  # sin --fold: lo encuentra solo
    with Image.open(out) as im:
        assert im.width == 400 - fold


def test_halves_of_two_heights_are_refused(tmp_path):
    _half(tmp_path, "left.png")
    _half(tmp_path, "right.png", height=100)
    with pytest.raises(SystemExit) as exc:
        _run(tmp_path, ("fold", 0))
    assert "one opening is cut at one height" in str(exc.value)


def test_a_fold_past_the_halves_is_refused(tmp_path):
    _half(tmp_path, "left.png")
    _half(tmp_path, "right.png")
    with pytest.raises(SystemExit) as exc:
        _run(tmp_path, ("fold", 500))
    assert "--fold is from 0 to" in str(exc.value)


def test_spread_runs_from_the_cli_and_writes_the_opening(tmp_path, capsys):
    _half(tmp_path, "left.png", gutter=10)
    _half(tmp_path, "right.png", gutter=10, side="left")
    out = tmp_path / "cli.png"
    assert cli.main(["spread", str(tmp_path / "left.png"), str(tmp_path / "right.png"), "--out", str(out)]) == 0
    assert out.is_file()
    assert "fold" in capsys.readouterr().out


def test_two_halves_that_do_not_match_share_no_fold(tmp_path):
    """Dos mitades que no son la misma apertura no se cortan por un pliegue que no existe."""
    left = Image.new("L", (200, 120), 235)
    ImageDraw.Draw(left).rectangle([180, 0, 199, 119], fill=20)   # banda oscura en el borde interior
    right = Image.new("L", (200, 120), 235)
    ImageDraw.Draw(right).rectangle([0, 0, 19, 119], fill=230)    # banda clara: no es la misma
    assert mosaic.detect_fold(left, right) == 0
    out = tmp_path / "opening.png"
    left.save(tmp_path / "left.png")
    right.save(tmp_path / "right.png")
    assert _run(tmp_path, out=out) == 0
    with Image.open(out) as im:
        assert im.width == 400  # sin pliegue: se pegan, no se solapan
