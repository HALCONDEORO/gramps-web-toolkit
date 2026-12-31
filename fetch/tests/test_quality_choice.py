"""iiif-quality: the quality an Image API is asked for, chosen from what the page measures."""
import json

import pytest

from gwt_fetch import cli, iiif, quality_choice

PIL = pytest.importorskip("PIL")
from PIL import Image, ImageDraw  # noqa: E402


def _page(tmp_path, name="0001.png", *, paper=235, ink=30, midtones=0, colour=False, size=(200, 260)):
    """A page of paper with lines of ink, optionally with a share of pixels in mid grey and with a coloured stamp."""
    im = Image.new("RGB", size, (paper, paper, paper))
    d = ImageDraw.Draw(im)
    for i in range(6):
        y = 30 + i * 36
        d.rectangle([20, y, size[0] - 20, y + 8], fill=(ink, ink, ink))
    if midtones:
        # una zona de gris intermedio: lo que separa una pagina de dos tonos de una con medios tonos
        height = int(size[1] * midtones)
        d.rectangle([20, 0, size[0] - 20, height], fill=(130, 130, 130))
    if colour:
        d.rectangle([120, 200, 170, 240], fill=(190, 40, 40))  # un sello rojo
    path = tmp_path / name
    im.save(path)
    return path


def _numbers(path):
    with Image.open(path) as im:
        return quality_choice._numbers(im.convert("RGB"))


def test_a_page_with_colour_of_its_own_keeps_it(tmp_path):
    measured = _numbers(_page(tmp_path, colour=True))
    quality, why = quality_choice.choose(measured)
    assert quality == "color"
    assert "colour" in why


def test_a_page_of_faint_ink_is_asked_for_in_grey(tmp_path):
    measured = _numbers(_page(tmp_path, ink=170, paper=205))
    quality, why = quality_choice.choose(measured)
    assert quality == "gray"
    assert "colour planes carry noise" in why


def test_a_page_already_in_two_tones_is_asked_for_bitonal(tmp_path):
    measured = _numbers(_page(tmp_path))
    quality, why = quality_choice.choose(measured)
    assert quality == "bitonal"
    assert "already two" in why


def test_a_page_with_midtones_and_contrast_is_asked_for_native(tmp_path):
    measured = _numbers(_page(tmp_path, midtones=0.5))
    quality, why = quality_choice.choose(measured)
    assert quality == "native"
    assert "midtones" in why


def test_the_choice_says_what_the_page_would_measure_after_it(tmp_path):
    with Image.open(_page(tmp_path)) as im:
        page = im.convert("RGB")
    assert quality_choice.after(page, "native") == quality_choice.after(page, "color")
    assert quality_choice.after(page, "bitonal") >= quality_choice.after(page, "gray")


def test_the_folder_answers_one_row_per_view_and_counts_them(tmp_path, capsys):
    _page(tmp_path, "0001.png", colour=True)
    _page(tmp_path, "0002.png")
    (tmp_path / "0003.png").write_bytes(b"<html>403</html>")
    args = type("A", (), {"folder": str(tmp_path), "json": True})()
    assert quality_choice.run(args, None) == 0
    rows = {row["file"]: row for row in json.loads(capsys.readouterr().out)}
    assert rows["0001.png"]["quality"] == "color"
    assert rows["0002.png"]["quality"] == "bitonal"
    assert rows["0003.png"]["why"] == "not an image"


def test_the_command_runs_from_the_cli_and_reads_no_network(tmp_path, monkeypatch):
    from gwt_fetch import net

    monkeypatch.setattr(net, "Client", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no network")))
    _page(tmp_path)
    assert cli.main(["iiif-quality", "--folder", str(tmp_path)]) == 0


class _Resp:
    def __init__(self, body, ctype="image/jpeg", status=200):
        self.content = body
        self.headers = {"Content-Type": ctype}
        self.status_code = status
        self.ok = status < 400

    def raise_for_status(self):
        if not self.ok:
            raise RuntimeError(self.status_code)

    def close(self):
        pass


class _Client:
    """A server that answers one info.json and then the image the run asks for, keeping the URL it was asked."""

    def __init__(self):
        self.asked = []

    def json(self, url, **kw):
        return {"width": 200, "height": 260, "profile": "level2", "preferredFormats": ["image/jpeg"]}

    def get(self, url, **kw):
        self.asked.append(url)
        from io import BytesIO
        buf = BytesIO()
        Image.new("L", (200, 260), 235).save(buf, "JPEG")
        return _Resp(buf.getvalue())


class _Store:
    rows = {}

    def find(self, stem):
        return None

    def done(self, *a, **k):
        return False

    def write(self, *a, **k):
        return None


def test_the_quality_reaches_the_url_the_run_asks_for(tmp_path, monkeypatch):
    client = _Client()
    monkeypatch.setattr(iiif, "pixel_size", lambda body: (200, 260))
    monkeypatch.setattr(iiif, "pixel_width", lambda body: 200)
    assert iiif._fetch_native(client, _Store(), "0001", "a", "https://archive.invalid/a", "s", "r",
                              None, "auto", "gray")
    assert client.asked[-1] == "https://archive.invalid/a/full/200,260/0/gray.jpg"


def test_the_default_quality_is_the_one_the_api_calls_default(tmp_path, monkeypatch):
    client = _Client()
    monkeypatch.setattr(iiif, "pixel_size", lambda body: (200, 260))
    monkeypatch.setattr(iiif, "pixel_width", lambda body: 200)
    assert iiif._fetch_native(client, _Store(), "0001", "a", "https://archive.invalid/a", "s", "r")
    assert client.asked[-1].endswith("/0/default.jpg")


def test_a_thin_ring_of_colour_is_not_turned_grey(tmp_path):
    """A stamp ringed in red, six pixels wide on a 200x200 page, is half a percent of it: the colour has to be seen
    anyway, because a bitonal copy would turn that ring grey and a reader would lose the mark."""
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (1200, 1600), (245, 245, 240))  # a view of a book, not a thumbnail
    ImageDraw.Draw(im).ellipse([300, 500, 900, 1100], outline=(190, 30, 30), width=6)
    path = tmp_path / "0001_sello.jpg"
    im.save(path)
    row = quality_choice.read(path)
    assert float(row["colour"].rstrip("%")) < 1.0, f"the ring is a thin mark: {row['colour']}"
    assert row["quality"] == "color", row
