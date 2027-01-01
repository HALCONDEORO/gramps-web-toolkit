"""gwt-fetch fs-image: the native JPEG of a FamilySearch image, from invented answers, with no network."""
import base64
import json
import types

import pytest

from gwt_fetch import fs_image


class Answer:
    def __init__(self, status=200, body=b"", ctype="image/jpeg"):
        self.status_code = status
        self.content = body
        self.headers = {"Content-Type": ctype}


class Fake:
    """A client that answers one address, and remembers what it was asked for and with which headers."""

    def __init__(self, answer):
        self.answer = answer
        self.asked = []
        self.headers = {}
        self.referer = None

    def get(self, url, **kw):
        self.asked.append(url)
        self.headers = dict(kw.get("headers") or {})
        self.referer = kw.get("referer")
        return self.answer


JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"invented page" * 40
ARK = "3:1:939K-GG99-L7"


def args(**kw):
    base = {"ark": ARK, "out": None, "cookie_file": None, "host": None}
    base.update(kw)
    return types.SimpleNamespace(**base)


def test_the_ark_is_read_from_a_bare_ark_an_address_or_a_viewer_url():
    assert fs_image.ark_of(ARK) == ARK
    assert fs_image.ark_of(f"ark:/61903/{ARK}") == ARK
    assert fs_image.ark_of(f"https://www.familysearch.org/ark:/61903/{ARK}?i=0") == ARK
    assert fs_image.ark_of(ARK.lower()) == ARK


def test_a_film_ark_or_a_person_ark_is_refused_where_it_is_read():
    # un ark de film o de registro no es una imagen: se dice aqui y no como un 404 que parece una pagina ausente
    for wrong in ("", "004444147", "ark:/61903/1:1:ABCD-123"):
        with pytest.raises(ValueError, match="no image ark"):
            fs_image.ark_of(wrong)


def test_the_address_is_the_deep_zoom_one_that_serves_the_whole_page():
    assert fs_image.address(ARK) == f"https://www.familysearch.org/dz/v1/ark:/61903/{ARK}/dist.jpg"
    assert fs_image.address(ARK, "https://example.org/") == f"https://example.org/dz/v1/ark:/61903/{ARK}/dist.jpg"


def test_an_answer_that_is_the_jpeg_is_the_page():
    data, how = fs_image.read_image(Answer(200, JPEG_BYTES, "image/jpeg"))
    assert data == JPEG_BYTES and how == "one JPEG"


def test_an_answer_that_carries_the_page_in_base64_pieces_is_joined_in_order():
    # la respuesta del servidor de recortes llega en trozos: se unen en el orden en que vienen
    first, second = JPEG_BYTES[:60], JPEG_BYTES[60:]
    payload = {"imageData": [base64.b64encode(first).decode(), base64.b64encode(second).decode()]}
    data, how = fs_image.read_image(Answer(200, json.dumps(payload).encode(), "application/json"))
    assert data == JPEG_BYTES
    assert "base64" in how


def test_a_json_answer_with_no_image_is_not_a_page():
    payload = {"message": "no image here", "pieces": ["not base64 at all", base64.b64encode(b"plain text").decode()]}
    with pytest.raises(ValueError, match="no image"):
        fs_image.read_image(Answer(200, json.dumps(payload).encode(), "application/json"))


def test_a_login_page_or_a_challenge_is_named_and_never_saved():
    with pytest.raises(ValueError, match="login page"):
        fs_image.read_image(Answer(200, b"<html>Sign in to FamilySearch</html>", "text/html"))
    with pytest.raises(ValueError, match="challenge"):
        fs_image.read_image(Answer(200, b"<html>please solve this captcha</html>", "text/html"))


def test_one_image_is_saved_and_said(tmp_path, capsys):
    out = tmp_path / "vista.jpg"
    client = Fake(Answer(200, JPEG_BYTES, "image/jpeg"))
    assert fs_image.run(args(out=str(out)), client) == 0
    assert out.read_bytes() == JPEG_BYTES
    assert not list(tmp_path.glob("*.part"))
    assert client.asked == [f"https://www.familysearch.org/dz/v1/ark:/61903/{ARK}/dist.jpg"]
    assert "one JPEG" in capsys.readouterr().out


def test_a_refusal_saves_nothing_and_says_why(tmp_path, capsys):
    out = tmp_path / "vista.jpg"
    assert fs_image.run(args(out=str(out)), Fake(Answer(403, b"", "text/html"))) == 3
    assert not out.exists()
    assert "session did not get through" in capsys.readouterr().err


def test_a_login_page_instead_of_the_image_saves_nothing(tmp_path, capsys):
    out = tmp_path / "vista.jpg"
    answer = Answer(200, b"<html>Sign in</html>", "text/html")
    assert fs_image.run(args(out=str(out)), Fake(answer)) == 1
    assert not out.exists()
    assert "nothing was saved" in capsys.readouterr().err


def test_the_session_cookie_travels_with_the_request(tmp_path):
    cookies = tmp_path / "cookies.txt"
    cookies.write_text("Cookie: FS_SESSION=invented; other=1\n", encoding="utf-8")
    client = Fake(Answer(200, JPEG_BYTES, "image/jpeg"))
    assert fs_image.run(args(out=str(tmp_path / "v.jpg"), cookie_file=str(cookies)), client) == 0
    assert client.headers.get("Cookie") == "FS_SESSION=invented; other=1"
    assert client.referer.endswith(f"ark:/61903/{ARK}")


def test_an_ark_that_is_not_an_image_is_refused_before_any_request(tmp_path, capsys):
    client = Fake(Answer(200, JPEG_BYTES, "image/jpeg"))
    assert fs_image.run(args(ark="004444147", out=str(tmp_path / "x.jpg")), client) == 2
    assert client.asked == []
    assert "no image ark" in capsys.readouterr().err
