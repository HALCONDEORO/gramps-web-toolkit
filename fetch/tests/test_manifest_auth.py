"""manifest-auth: the authentication a manifest declares, and the public source that never gets one."""
import json

import pytest

from gwt_fetch import cli, manifest_auth

SECRET = "SESSID=abc123; token=zzz999"


def _manifest(tmp_path, service=None, name="manifest.json"):
    """A small manifest, with an authentication service at the top when one is given."""
    body = {"@context": "http://iiif.io/api/presentation/3/context.json", "type": "Manifest", "id": "m", "items": []}
    if service:
        body["service"] = service
    path = tmp_path / name
    path.write_text(json.dumps(body), encoding="utf-8")
    return path


def _cookie_service(endpoint="https://archive.invalid/auth/cookie"):
    return {"@id": endpoint, "@type": "AuthCookieService1", "profile": "http://iiif.io/api/auth/1/cookie"}


def test_a_manifest_that_declares_a_cookie_service_says_so(tmp_path):
    got = manifest_auth.declared(json.loads(_manifest(tmp_path, _cookie_service()).read_text(encoding="utf-8")))
    assert got == {"kind": "cookie", "endpoint": "https://archive.invalid/auth/cookie", "profile": "AuthCookieService1"}


def test_a_token_service_is_read_as_a_token(tmp_path):
    service = {"id": "https://archive.invalid/auth/token", "type": "AuthTokenService1"}
    got = manifest_auth.declared(json.loads(_manifest(tmp_path, service).read_text(encoding="utf-8")))
    assert got["kind"] == "token" and got["endpoint"] == "https://archive.invalid/auth/token"


def test_a_manifest_with_no_service_declares_nothing(tmp_path):
    assert manifest_auth.declared(json.loads(_manifest(tmp_path).read_text(encoding="utf-8"))) is None


def test_the_header_carries_the_session_where_the_archive_asked_for_one():
    auth = {"kind": "cookie", "endpoint": "https://archive.invalid/auth/cookie", "profile": "AuthCookieService1"}
    assert manifest_auth.headers_for("https://archive.invalid/iiif/1", auth, SECRET, known=[]) == {"Cookie": SECRET}
    token = {"kind": "token", "endpoint": "https://archive.invalid/t", "profile": "AuthTokenService1"}
    assert manifest_auth.headers_for("https://archive.invalid/iiif/1", token, "abc", known=[]) == {
        "Authorization": "Bearer abc"}


def test_no_declaration_means_no_header_even_with_a_session():
    assert manifest_auth.headers_for("https://archive.invalid/iiif/1", None, SECRET, known=[]) == {}


def test_a_public_source_never_gets_a_session():
    auth = {"kind": "cookie", "endpoint": "https://archive.invalid/auth", "profile": "AuthCookieService1"}
    with pytest.raises(manifest_auth.PublicSource) as exc:
        manifest_auth.headers_for("https://archives.touraine.fr/iiif/1", auth, SECRET)
    assert "reads without a credential" in str(exc.value)


def test_the_route_catalogue_is_what_makes_a_source_public():
    assert "archives.touraine.fr" in manifest_auth.routes()
    assert manifest_auth.public_host("https://archives.touraine.fr/x", None)
    assert manifest_auth.public_host("https://sub.archives.touraine.fr/x", None)
    assert not manifest_auth.public_host("https://other.invalid/x", None)


def test_the_redaction_takes_the_session_out_of_a_line():
    assert manifest_auth.redact(f"sent Cookie: {SECRET} to the archive", SECRET) == "sent Cookie: *** to the archive"
    assert SECRET not in manifest_auth.redact(f"log {SECRET}", SECRET)
    assert manifest_auth.redact("nothing here", None) == "nothing here"


def _netscape(tmp_path, domain, name="SESSID", value=None):
    """A cookie file in the format a browser writes: the domain is the first field and the cookie the last two."""
    path = tmp_path / "cookies.txt"
    path.write_text(f"{domain}\tFALSE\t/\tTRUE\t1900000000\t{name}\t{value or SECRET}\n", encoding="utf-8")
    return path


def test_the_command_says_a_header_would_be_sent_and_prints_no_secret(tmp_path, capsys):
    path = _manifest(tmp_path, _cookie_service())
    cookies = _netscape(tmp_path, "archive.invalid")
    args = type("A", (), {"manifest": str(path), "url": "https://archive.invalid/iiif/1",
                          "cookie_file": str(cookies), "public_host": None, "json": False})()
    assert manifest_auth.run(args, None) == 0
    out, err = capsys.readouterr()
    assert "yes" in out and "Cookie" in out
    assert SECRET not in out and SECRET not in err


def test_the_command_refuses_a_public_source(tmp_path, capsys):
    path = _manifest(tmp_path, _cookie_service())
    cookies = _netscape(tmp_path, "archives.touraine.fr")
    args = type("A", (), {"manifest": str(path), "url": "https://archives.touraine.fr/iiif/1",
                          "cookie_file": str(cookies), "public_host": None, "json": True})()
    assert manifest_auth.run(args, None) == 1
    out, err = capsys.readouterr()
    row = json.loads(out)[0]
    assert row["public"] == "yes" and row["send"] == "no"
    assert SECRET not in out and SECRET not in err


def test_a_manifest_that_declares_nothing_exits_one(tmp_path, capsys):
    path = _manifest(tmp_path)
    args = type("A", (), {"manifest": str(path), "url": "https://archive.invalid/iiif/1",
                          "cookie_file": None, "public_host": None, "json": True})()
    assert manifest_auth.run(args, None) == 1
    assert json.loads(capsys.readouterr().out)[0]["why"] == "the manifest declares no authentication"


def test_a_declaration_without_a_session_says_what_is_missing(tmp_path, capsys):
    path = _manifest(tmp_path, _cookie_service())
    args = type("A", (), {"manifest": str(path), "url": "https://archive.invalid/iiif/1",
                          "cookie_file": None, "public_host": None, "json": True})()
    assert manifest_auth.run(args, None) == 1
    assert "--cookie-file" in json.loads(capsys.readouterr().out)[0]["why"]


def test_the_command_reads_no_network(tmp_path, monkeypatch):
    from gwt_fetch import net

    monkeypatch.setattr(net, "Client", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no network")))
    path = _manifest(tmp_path, _cookie_service())
    assert cli.main(["manifest-auth", "--manifest", str(path)]) == 1


def test_a_cookie_of_another_domain_is_never_sent(tmp_path, capsys):
    """A session for one archive is not a session for another: a manifest naming another host must not pull it out."""
    path = _manifest(tmp_path, _cookie_service())
    cookies = _netscape(tmp_path, "archives.touraine.fr")
    args = type("A", (), {"manifest": str(path), "url": "https://otro-archivo.example/iiif/1",
                          "cookie_file": str(cookies), "public_host": None, "json": False})()
    assert manifest_auth.run(args, None) == 1
    out, err = capsys.readouterr()
    assert "no" in out.split("\n")[1]
    assert "holds no cookie for otro-archivo.example" in err
    assert SECRET not in out and SECRET not in err


def test_a_bare_cookie_line_names_no_domain_and_is_refused(tmp_path, capsys):
    """A line that only says `Cookie: a=b` cannot be bound to a host, so it is refused rather than guessed at."""
    path = _manifest(tmp_path, _cookie_service())
    cookies = tmp_path / "cookies.txt"
    cookies.write_text(f"Cookie: {SECRET}\n", encoding="utf-8")
    args = type("A", (), {"manifest": str(path), "url": "https://archive.invalid/iiif/1",
                          "cookie_file": str(cookies), "public_host": None, "json": False})()
    assert manifest_auth.run(args, None) == 1
    _out, err = capsys.readouterr()
    assert "names no domain" in err
    assert SECRET not in err


def test_a_subdomain_of_the_cookie_domain_gets_it(tmp_path, capsys):
    path = _manifest(tmp_path, _cookie_service())
    cookies = _netscape(tmp_path, ".archive.invalid")
    args = type("A", (), {"manifest": str(path), "url": "https://iiif.archive.invalid/iiif/1",
                          "cookie_file": str(cookies), "public_host": None, "json": False})()
    assert manifest_auth.run(args, None) == 0
    out, err = capsys.readouterr()
    assert "yes" in out and SECRET not in out and SECRET not in err
