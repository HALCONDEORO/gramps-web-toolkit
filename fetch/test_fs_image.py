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
    base = {"ark": ARK, "out": None, "cookie_file": None, "host": None, "from_b64": None}
    base.update(kw)
    return types.SimpleNamespace(**base)


def test_the_ark_is_read_from_a_bare_ark_an_address_or_a_viewer_url():
    assert fs_image.ark_of(ARK) == ARK
    # el ultimo grupo no siempre son dos caracteres: los arks reales vienen 4-4-2, 4-4-3 y 4-4-4
    for shape in ("3:1:S3HY-DYZ9-V1B", "3:1:3QS7-89M1-2Z9X", "3:1:S3HY-DYZ9-V1"):
        assert fs_image.ark_of(shape) == shape
    assert fs_image.ark_of("ark:/61903/3:1:S3HY-DYZ9-V1B?i=3") == "3:1:S3HY-DYZ9-V1B"


def test_a_longer_ark_is_refused_instead_of_cut_short():
    # recortar un ark en silencio pide otra pagina y el 404 culpa a la direccion
    for longer in ("3:1:S3HY-DYZ9-V1B2X", "3:1:S3HY-DYZ9-V1B-EXTRA", "3:1:S3HY-DYZ9-V1BZZ"):
        with pytest.raises(ValueError, match="no image ark"):
            fs_image.ark_of(longer)
    assert fs_image.ark_of(f"ark:/61903/{ARK}") == ARK
    assert fs_image.ark_of(f"https://www.familysearch.org/ark:/61903/{ARK}?i=0") == ARK
    assert fs_image.ark_of(ARK.lower()) == ARK


def test_a_film_ark_or_a_person_ark_is_refused_where_it_is_read():
    # un ark de film o de registro no es una imagen: se dice aqui y no como un 404 que parece una pagina ausente
    for wrong in ("", "004444147", "ark:/61903/1:1:ABCD-123"):
        with pytest.raises(ValueError, match="no image ark"):
            fs_image.ark_of(wrong)


def test_the_address_is_the_deep_zoom_one_that_serves_the_whole_page():
    # la forma real, leida de la red del visor: el servidor de imagenes no es www y el ark va sin ark:/61903/
    assert fs_image.address(ARK) == (f"https://sg30p0.familysearch.org/service/records/storage/deepzoomcloud/dz/v1/"
                                     f"{ARK}/dist.jpg")
    assert fs_image.address(ARK, "https://example.org/") == (
        f"https://example.org/service/records/storage/deepzoomcloud/dz/v1/{ARK}/dist.jpg")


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
    assert client.asked == [f"https://sg30p0.familysearch.org/service/records/storage/deepzoomcloud/dz/v1/{ARK}/dist.jpg"]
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


NETSCAPE = """# Netscape HTTP Cookie File
.familysearch.org\tTRUE\t/\tTRUE\t1790000000\tFS_SESSION\tinvented
.example.org\tTRUE\t/\tFALSE\t1790000000\tOTHER\t1
"""


def test_a_netscape_file_of_familysearch_cookies_sends_its_cookies(tmp_path):
    # la forma que produce cualquier extension de exportacion: sin esto la cabecera iba vacia y el lector veia login
    cookies = tmp_path / "cookies.txt"
    cookies.write_text(NETSCAPE, encoding="utf-8")
    client = Fake(Answer(200, JPEG_BYTES, "image/jpeg"))
    assert fs_image.run(args(out=str(tmp_path / "v.jpg"), cookie_file=str(cookies)), client) == 0
    assert client.headers.get("Cookie") == "FS_SESSION=invented"


def test_a_netscape_file_of_another_site_sends_nothing(tmp_path):
    cookies = tmp_path / "cookies.txt"
    cookies.write_text("archives.touraine.fr\tTRUE\t/\tTRUE\t1790000000\tAD37\tsecret\n", encoding="utf-8")
    client = Fake(Answer(200, JPEG_BYTES, "image/jpeg"))
    assert fs_image.run(args(out=str(tmp_path / "v.jpg"), cookie_file=str(cookies)), client) == 0
    assert "Cookie" not in client.headers


def test_an_image_ark_is_the_page_group_not_any_word(tmp_path, capsys):
    for wrong in ("3:1:film", "ark:/61903/1:1:ABCD-123", "3:1:"):
        client = Fake(Answer(200, JPEG_BYTES, "image/jpeg"))
        assert fs_image.run(args(ark=wrong, out=str(tmp_path / "x.jpg")), client) == 2
        assert client.asked == []
    assert "no image ark" in capsys.readouterr().err


def test_an_existing_file_is_kept_unless_forced(tmp_path, capsys):
    out = tmp_path / "vista.jpg"
    out.write_bytes(b"lo que el lector ya tenia")
    assert fs_image.run(args(out=str(out)), Fake(Answer(200, JPEG_BYTES, "image/jpeg"))) == 1
    assert out.read_bytes() == b"lo que el lector ya tenia"
    assert "already there" in capsys.readouterr().err
    forced = args(out=str(out))
    forced.force = True
    assert fs_image.run(forced, Fake(Answer(200, JPEG_BYTES, "image/jpeg"))) == 0
    assert out.read_bytes() == JPEG_BYTES


def test_a_host_that_is_not_https_is_refused_before_the_cookie_travels(tmp_path, capsys):
    client = Fake(Answer(200, JPEG_BYTES, "image/jpeg"))
    for bad in ("http://example.org", "ftp://example.org"):
        assert fs_image.run(args(out=str(tmp_path / "v.jpg"), host=bad), client) == 2
    assert client.asked == []
    assert "not an https address" in capsys.readouterr().err
    assert fs_image.host_of("example.org") == "https://example.org"      # un host a secas es https


def test_the_command_reaches_the_request_and_says_a_403(tmp_path, monkeypatch, capsys):
    # el cliente se construye en la rama de fs-image: antes no existia y el comando reventaba con UnboundLocalError
    from gwt_fetch import cli, net

    class Client:
        def __init__(self, *a, **kw):
            self.kw = kw

        def get(self, url, **kw):
            return Answer(403, b"", "text/html")

    monkeypatch.setattr(net, "Client", Client)
    out = tmp_path / "vista.jpg"
    code = cli.main(["fs-image", "--ark", ARK, "--out", str(out)])
    assert code == 3
    assert not out.exists()
    assert "session did not get through" in capsys.readouterr().err


def test_the_bytes_a_browser_hands_over_become_the_file(tmp_path, capsys):
    # la sesion no sale del navegador: el navegador trae los bytes y el comando hace el fichero
    blob = base64.b64encode(JPEG_BYTES).decode()
    handed = tmp_path / "b64.txt"
    handed.write_text(blob, encoding="utf-8")
    client = Fake(Answer(403, b"", "text/html"))
    out = tmp_path / "vista.jpg"
    assert fs_image.run(args(out=str(out), from_b64=str(handed)), client) == 0
    assert out.read_bytes() == JPEG_BYTES
    assert client.asked == []                                  # no se pide nada: los bytes ya estan
    assert "from the browser's bytes" in capsys.readouterr().out


def test_the_pieces_of_a_browser_hand_over_are_joined(tmp_path):
    blob = base64.b64encode(JPEG_BYTES).decode()
    handed = tmp_path / "pieces.txt"
    handed.write_text("\n".join(blob[i:i + 100] for i in range(0, len(blob), 100)), encoding="utf-8")
    out = tmp_path / "vista.jpg"
    assert fs_image.run(args(out=str(out), from_b64=str(handed)), Fake(Answer(403))) == 0
    assert out.read_bytes() == JPEG_BYTES


def test_what_a_browser_hands_over_is_checked_like_any_other_answer(tmp_path, capsys):
    for wrong, why in ((b"this is not base64 at all", "not base64"),
                       (base64.b64encode(b"plain text, no image"), "does not start like")):
        handed = tmp_path / "b64.txt"
        handed.write_bytes(wrong)
        out = tmp_path / "vista.jpg"
        assert fs_image.run(args(out=str(out), from_b64=str(handed)), Fake(Answer(200, JPEG_BYTES))) == 1
        assert not out.exists()
        assert why in capsys.readouterr().err
