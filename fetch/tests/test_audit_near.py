"""`duplicates --near`: the same page saved twice, which sha256 cannot see.

A roll of film photographs one leaf on two frames and the two files are not the same bytes: one is re-encoded,
cropped or slightly shifted, and sha256 calls them different pages. A 64-bit dHash of the layout does see it, and
the command says how many bits apart the two are, because the number is the evidence a reader decides on.
"""
import json

from PIL import Image, ImageDraw

from gwt_fetch import audit, cli


def _page(tmp_path, name, *, lines=8, pitch=40, band=9, width=300, shift=0, seed=0):
    im = Image.new("L", (width, pitch * lines), 238)
    d = ImageDraw.Draw(im)
    for i in range(lines):
        y = i * pitch + (pitch - band) // 2
        d.rectangle([12 + shift + (seed % 3), y, width - 12 - shift, y + band], fill=25)
    path = tmp_path / name
    im.save(path)
    return path


def test_a_re_encoded_page_is_reported_as_probable(tmp_path):
    first = _page(tmp_path, "0001_a.png")
    second = _page(tmp_path, "0002_b.jpg")  # the same page, written by another encoder
    Image.open(second).save(second, "JPEG", quality=70)
    near = audit.near_duplicates(tmp_path)
    pairs = {(v, o) for v, o, _bits in near} | {(o, v) for v, o, _bits in near}
    assert ("0002_b.jpg", "0001_a.png") in pairs
    assert all(bits <= audit.NEAR_SAME for _v, _o, bits in near)


def test_two_different_pages_are_not_reported(tmp_path):
    _page(tmp_path, "0001_a.png")
    _page(tmp_path, "0002_b.png", lines=3, pitch=90, band=40, seed=2)
    assert audit.near_duplicates(tmp_path) == []


def _reencoded(tmp_path):
    """The same page written by another encoder: different bytes, same layout."""
    _page(tmp_path, "0001_a.png")
    second = _page(tmp_path, "0002_b.png")
    Image.open(second).save(second, "JPEG", quality=70)


def test_the_bits_are_the_evidence(tmp_path):
    _reencoded(tmp_path)
    (view, other, bits), = audit.near_duplicates(tmp_path)
    assert 0 <= bits <= audit.NEAR_SAME
    assert {view, other} == {"0001_a.png", "0002_b.png"}


def test_a_file_that_is_not_an_image_is_left_out(tmp_path):
    _page(tmp_path, "0001_a.png")
    (tmp_path / "0002_refusal.jpg").write_bytes(b"<html>not an image</html>")
    assert audit.near_duplicates(tmp_path) == []


def test_the_command_says_probable_and_exits_1(tmp_path, capsys):
    _reencoded(tmp_path)
    assert cli.main(["duplicates", "--dir", str(tmp_path), "--near"]) == 1
    err = capsys.readouterr().err
    assert "probable" in err
    assert "open the pair" in err


def test_without_near_the_command_answers_about_bytes_only(tmp_path, capsys):
    _reencoded(tmp_path)
    assert cli.main(["duplicates", "--dir", str(tmp_path)]) == 0


def test_the_json_carries_the_bits(tmp_path, capsys):
    _reencoded(tmp_path)
    assert cli.main(["duplicates", "--dir", str(tmp_path), "--near", "--json"]) == 1
    answer = json.loads(capsys.readouterr().out)
    assert answer["duplicates"] == []
    assert answer["near_duplicates"][0]["bits"] <= audit.NEAR_SAME
