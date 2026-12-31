"""What one info.json declares decides the size and the format that are asked for.

The three size forms of item 12 and the format choice of item 15 are read from an invented info.json,
never from a live server.
"""
import pytest

from gwt_fetch.iiif_profile import format_for, formats, level, size_param

LEVEL2 = {"profile": "http://iiif.io/api/image/2/level2.json", "width": 2400, "height": 3600}
LEVEL1 = {"profile": "http://iiif.io/api/image/2/level1.json", "width": 2400, "height": 3600}
LEVEL0 = {"profile": "http://iiif.io/api/image/2/level0.json", "width": 2400, "height": 3600}
FEATURES2 = {"profile": ["http://iiif.io/api/image/2/level2.json", "sizeByWh", "sizeByConfinedWh",
                         "sizeByW", "sizeByH", "sizeByPct", "full"], "width": 2400}


def test_the_level_is_read_from_the_profile_string_or_its_features():
    assert level(LEVEL2) == 2
    assert level(LEVEL1) == 1
    assert level(LEVEL0) == 0
    assert level(FEATURES2) == 2
    assert level({}) == 1  # no profile: the commoner server, and a 400 is reported if it is not


def test_the_three_size_forms_of_a_level_two_level_one_and_level_zero_server():
    assert size_param(LEVEL2, 1200) == "1200,3600"  # sizeByWh: the exact box, so the width is the width asked for
    assert size_param(LEVEL1, 1200) == "1200,"  # sizeByW
    assert size_param(LEVEL0, 1200) == "full"  # a width is a request this server does not serve


def test_a_level_two_server_without_a_height_gets_the_width_alone():
    """A confined box would cap the height at the width and shrink a vertical page; without a height to
    name, the width alone is asked for, which level 2 also serves."""
    assert size_param({"profile": "level2", "width": 2400}, 1200) == "1200,"


def test_a_width_that_is_not_a_width_is_refused():
    with pytest.raises(ValueError):
        size_param(LEVEL2, 0)


def test_the_formats_declared_are_read_preferred_first():
    info = {"preferredFormats": ["image/jpeg"], "extraFormats": ["image/png", "image/jpeg"]}
    assert formats(info) == ["jpg", "png"]
    assert formats({}) == []


def test_a_jpeg_is_asked_for_when_the_server_serves_one():
    assert format_for({"preferredFormats": ["image/jpeg"]}) == "jpg"
    assert format_for({}) == "jpg"  # nothing declared: every Image API serves a JPEG
    assert format_for({"preferredFormats": ["image/png"]}) == "png"


def test_a_server_that_declares_only_formats_this_toolkit_cannot_read_gets_a_jpeg():
    """A TIFF or a GIF is not read back for its width, so the run would refuse a file the server sent
    correctly; a JPEG is asked for instead."""
    assert format_for({"preferredFormats": ["image/tiff", "image/gif"]}) == "jpg"
    assert format_for({"preferredFormats": ["image/tiff"]}, "png") == "jpg"


def test_a_png_is_asked_for_only_when_the_server_declares_it():
    assert format_for({"preferredFormats": ["image/jpeg"], "extraFormats": ["image/png"]}, "png") == "png"
    assert format_for({"preferredFormats": ["image/jpeg"]}, "png") == "jpg"  # never a PNG name on a JPEG body
    assert format_for({"preferredFormats": ["image/png"]}, "jpg") == "png"  # the readable one it declares
    assert format_for({"preferredFormats": ["image/webp"]}, "jpg") == "jpg"  # webp is not read back for its width


def test_the_reader_asks_the_size_and_format_the_info_json_declares(tmp_path):
    """The URL a native fetch asks for carries the confined box and the declared extension."""
    import requests
    from gwt_fetch import iiif

    import io
    from PIL import Image
    info = {"profile": "http://iiif.io/api/image/2/level2.json", "width": 2, "height": 1,
            "preferredFormats": ["image/jpeg"], "extraFormats": ["image/png"]}
    buffer = io.BytesIO()
    Image.new("L", (2, 1), 255).save(buffer, format="PNG")
    png = buffer.getvalue()
    asked = []

    class Png:
        retries = 0

        def json(self, url, **kw):
            return info

        def get(self, url, **kw):
            asked.append(url)
            assert "/full/2,1/0/default.png" in url, url
            assert url.endswith("/0/default.png"), url
            response = requests.Response()
            response.url = url
            response.status_code = 200
            response.headers["Content-Type"] = "image/png"
            response._content = png
            response._content_consumed = True
            return response

    class Args:
        url = None
        image_base = "https://archives.example.fr/iiif/ark:/1/f1"
        pages = None
        native = True
        format = "png"
        labels = None
        list = False
        locators = None
        region = None
        pad = 0
        count = False
        probe = None

    Args.out = str(tmp_path)
    assert iiif.run(Args(), Png()) in (0, None)
    assert asked, "no image was asked for"
    assert any(p.suffix == ".png" for p in tmp_path.iterdir())
