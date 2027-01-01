"""fs_image: the native JPEG of a FamilySearch image by its ark, over HTTP, with the session the reader already has.

The viewer shows a page through a deep-zoom server, and the same server serves the whole page as one
full-resolution JPEG at `/dz/v1/ark:/61903/<ark>/dist.jpg`. Opened in a signed-in tab that address renders the
page; asked with the cookie of that tab it answers the bytes, so a reader gets the page on disk with one command
instead of a browser, a pan-and-screenshot loop or a script pasted in the console. The address shape was reported
by a reader and is treated as unverified until it loads: what comes back is read and named, never assumed.

What this does not do: it does not solve a challenge, guess or renew a session, or pull a film. One image per
command, with the person's own session, and a login page, a challenge or a refusal is reported as what it is
instead of being written to disk as if it were a page.
"""
from __future__ import annotations

import base64
import json
import re
import sys
from pathlib import Path

# la direccion real, leida de la red del visor: el servidor de imagenes no es www, y el ark va sin el prefijo
# ark:/61903/. Comprobado en vivo el 01/01 con una imagen abierta: sin sesion contesta 401 (anonymous session),
# y la forma que se usaba antes (www.../dz/v1/ark:/61903/<ark>/dist.jpg) contesta 404 con cuerpo vacio.
DEFAULT_HOST = "https://sg30p0.familysearch.org"
VIEWER_HOST = "https://www.familysearch.org"
STORAGE = "/service/records/storage/deepzoomcloud/dz/v1"
FS_HOST = "familysearch.org"
# el ultimo grupo de un ark de imagen no siempre son dos caracteres (S3HY-DYZ9-V1B es corriente), y el ark
# no puede seguir: sin el limite, `search` recortaria un ark mas largo y pediria una pagina que no existe
ARK = re.compile(r"(3:1:[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{2,4})(?![A-Z0-9-])", re.I)
JPEG = b"\xff\xd8\xff"
PNG = b"\x89PNG\r\n\x1a\n"
LOGIN = ("sign in", "signin", "login", "iniciar sesión", "identifier", "password")
GATE = ("challenge", "captcha", "are you a robot", "unusual traffic", "verifying")


def ark_of(text: str) -> str:
    """The image ark in what the reader has: the bare ark, an `ark:/61903/` address or a viewer URL.

    An image ark is `3:1:` and the group of the page, `AAAA-BBBB-CC` (the last part may be two, three or
    four characters). Anything else is refused here, where it is
    cheap, instead of as a 404 that reads like a page the archive does not have: a film (`3:1:film`), a record
    (`1:1:...`) or a person ark is not the image of one page."""
    found = ARK.search(text or "")
    if not found:
        raise ValueError(f"{text!r} carries no image ark (3:1:AAAA-BBBB-CC); a film, a record or a person ark is "
                         "not the image of one page")
    return found.group(1).upper()


def host_of(host: str | None) -> str:
    """The https address of the host asked for. A host that is not https is refused: the session cookie travels with
    this request, and a cookie does not go out over a plain connection."""
    text = (host or DEFAULT_HOST).strip().rstrip("/")
    if not text.startswith("https://"):
        if "://" in text:
            raise ValueError(f"{host!r} is not an https address; the session cookie travels with this request and "
                             "does not go out over a plain connection")
        text = "https://" + text
    return text


def address(ark: str, host: str | None = DEFAULT_HOST) -> str:
    """The address that serves the whole page as one JPEG, given the ark of the image."""
    return f"{host_of(host)}{STORAGE}/{ark_of(ark)}/dist.jpg"


def _image_start(data: bytes) -> bool:
    return data.startswith(JPEG) or data.startswith(PNG)


def chunks(payload) -> bytes:
    """The image an answer carries in pieces: the first run of base64 strings that decodes to the start of a JPEG or
    a PNG, joined in the order the answer lists them. The first piece is the only one that starts like an image, so
    the pieces after it are joined while they keep decoding. An answer with no such run yields nothing, so a
    message or a challenge page is never turned into a file."""
    def decoded(node):
        if not isinstance(node, str) or len(node) < 8:
            return None
        try:
            return base64.b64decode(node, validate=True)
        except (ValueError, TypeError):
            return None

    def joined(node):
        if not isinstance(node, list) or not node:
            return b""
        pieces = []
        for item in node:
            data = decoded(item)
            if data is None:
                return b""
            pieces.append(data)
        return b"".join(pieces)

    queue = [payload]
    while queue:
        node = queue.pop(0)
        if isinstance(node, list):
            data = joined(node)
            if data and _image_start(data):
                return data
            queue.extend(node)
        elif isinstance(node, dict):
            queue.extend(node.values())
        else:
            data = decoded(node)
            if data and _image_start(data):
                return data
    return b""


def _words(text: str, limit: int = 160) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text or "")).strip()[:limit]


def read_image(answer) -> tuple[bytes, str]:
    """The bytes of the page and how they arrived, from one answer: the JPEG itself, or the image in base64 pieces.

    A page that is not an image is refused by what it says: a login or a challenge is not an image this command
    can read, and saving its HTML as a page would hand the reader a file that opens as nothing."""
    ctype = (answer.headers.get("Content-Type") or "").lower()
    body = answer.content or b""
    if _image_start(body):
        return body, "one JPEG"
    if "json" in ctype or body.lstrip()[:1] in (b"{", b"["):
        try:
            payload = json.loads(body.decode("utf-8", "replace"))
        except ValueError:
            payload = None
        joined = chunks(payload) if payload is not None else b""
        if joined:
            return joined, f"{len(body)} bytes of base64 pieces"
        raise ValueError("a JSON answer that carries no image: the deep-zoom address may want another shape")
    low = (body.decode("utf-8", "replace") if body else "").lower()
    if any(marker in low for marker in GATE):
        raise ValueError(f"a challenge page instead of the image: {_words(low)}")
    if any(marker in low for marker in LOGIN):
        raise ValueError(f"a login page instead of the image, so the session is not signed in: {_words(low)}")
    raise ValueError(f"{ctype or 'no type'} instead of an image: {_words(body.decode('utf-8', 'replace'))}")



def from_b64(path: str | Path) -> bytes:
    """The image a browser handed over as base64: one blob, or the pieces of it one after another.

    A session that lives in a browser cannot be exported, and the image server wants a session even for a page
    that reads as open. So the browser fetches the bytes where the session is, and this turns what it hands over
    into the file. The bytes are checked like any other answer: they have to start like a JPEG or a PNG."""
    try:
        raw = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise ValueError(f"cannot read {path}: {exc}")
    text = "".join(part.strip() for part in raw.splitlines() if part.strip())
    try:
        data = base64.b64decode(text, validate=True)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"{path} is not base64: {exc}")
    if not _image_start(data):
        raise ValueError(f"{path} does not start like a JPEG or a PNG: {data[:4].hex()}")
    return data

def save(path: str | Path, data: bytes, force: bool = False) -> Path:
    """Write the page in one piece, so a run that dies leaves no half file.

    A page already at that address is not overwritten: a second run of the same ark would otherwise replace a file
    a reader may already have cropped or annotated. `--force` says to replace it."""
    out = Path(path)
    if out.exists() and not force:
        raise ValueError(f"{out} is already there; nothing was written (pass --force to replace it)")
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_suffix(out.suffix + ".part")
    part.write_bytes(data)
    part.replace(out)
    return out


def run(args, client) -> int:
    try:
        ark = ark_of(args.ark)
    except ValueError as exc:
        print(f"gwt-fetch fs-image: {exc}", file=sys.stderr)
        return 2
    if getattr(args, "from_b64", None):
        try:
            data = from_b64(args.from_b64)
        except ValueError as exc:
            print(f"gwt-fetch fs-image: {exc}; nothing was saved", file=sys.stderr)
            return 1
        try:
            out = save(args.out, data, force=getattr(args, "force", False))
        except ValueError as exc:
            print(f"gwt-fetch fs-image: {exc}", file=sys.stderr)
            return 1
        print(f"{out}\t{len(data)}\tfrom the browser's bytes")
        return 0
    headers = {"Accept": "image/jpeg, application/json;q=0.9"}
    try:
        host = host_of(getattr(args, "host", None))
    except ValueError as exc:
        print(f"gwt-fetch fs-image: {exc}", file=sys.stderr)
        return 2
    if getattr(args, "cookie_file", None):
        from .ad37_units import session_headers

        try:
            headers.update(session_headers(args.cookie_file, FS_HOST))
        except OSError as exc:
            print(f"gwt-fetch fs-image: cannot read the cookie file: {exc}", file=sys.stderr)
            return 2
    url = address(ark, host)
    answer = client.get(url, referer=f"{VIEWER_HOST}/ark:/61903/{ark}", headers=headers)
    if answer.status_code in (401, 403):
        print(f"gwt-fetch fs-image: HTTP {answer.status_code} for {ark}: the session did not get through. It may be "
              "signed out or expired, or this image may be restricted; this command neither renews a session nor "
              "reads past a restriction", file=sys.stderr)
        return 3
    if answer.status_code == 404:
        print(f"gwt-fetch fs-image: HTTP 404 for {ark}: either the ark is not one this archive serves or the "
              f"deep-zoom address is not the shape this command knows ({url})", file=sys.stderr)
        return 3
    if answer.status_code != 200:
        print(f"gwt-fetch fs-image: HTTP {answer.status_code} for {ark}, and nothing was saved", file=sys.stderr)
        return 3
    try:
        data, how = read_image(answer)
    except ValueError as exc:
        print(f"gwt-fetch fs-image: {ark}: {exc}; nothing was saved", file=sys.stderr)
        return 1
    try:
        out = save(args.out, data, force=getattr(args, "force", False))
    except ValueError as exc:
        print(f"gwt-fetch fs-image: {exc}", file=sys.stderr)
        return 1
    print(f"{out}\t{len(data)}\t{how}")
    return 0
