"""manifest-auth: the authentication a IIIF manifest declares, and the one rule that keeps it off a public source.

An archive that wants a session says so in its manifest: a canvas or the manifest itself carries a service of type
`AuthCookieService1`, `AuthTokenService1` or `AuthBasicHttpAuthentication1`, with the endpoint the toolkit would
have to go through. Reading that is the only way to know whether a view needs a session at all, and doing it by
hand is how a cookie ends up in a command line, in a shell history and in a log.

So this reads the declaration and answers one question: what header would be sent to that host, and may it be sent.
A public source is never sent one, whatever its manifest declares: the sources this toolkit reads without a
credential are the ones in its own route catalogue, and a declaration there is a mistake, a copy of another
archive's manifest or a trap, and none of the three is a reason to hand over a session.

Nothing here prints, logs or returns the value it carries. The answer names the header and the endpoint, and the
redaction takes the value out of any line a caller wants to write down, which is what "a clean log" means.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

AUTH_KINDS = {  # the service types IIIF defines for authentication, and the header each one gives
    "AuthCookieService1": "cookie",
    "AuthTokenService1": "token",
    "AuthBasicHttpAuthentication1": "basic",
}
HEADERS = {"cookie": "Cookie", "token": "Authorization", "basic": "Authorization"}
MASK = "***"
COLUMNS = ["declared", "kind", "endpoint", "host", "public", "send", "header", "why"]


class PublicSource(Exception):
    """A credential was about to be sent to a source the toolkit reads without one."""


def routes() -> list[str]:
    """The hosts of the route catalogue: the sources this toolkit reads with no credential at all."""
    folder = Path(__file__).with_name("tile_routes")
    hosts = []
    for path in sorted(folder.glob("*.json")):
        try:
            declared = json.loads(path.read_text(encoding="utf-8")).get("host")
        except (OSError, ValueError):
            continue
        if isinstance(declared, str) and declared and declared not in hosts:
            hosts.append(declared)
    return hosts


def host_of(url: str) -> str:
    """The host of an address, lowercased, without a port: what the public rule is decided on."""
    rest = url.split("://", 1)[-1]
    return rest.split("/", 1)[0].split("@")[-1].split(":")[0].lower()


def public_host(url: str, known: list[str] | None = None) -> bool:
    """Whether the host is one this toolkit reads without a credential, or a subdomain of one."""
    host = host_of(url)
    for declared in (routes() if known is None else known):
        bare = declared.lower()
        if host == bare or host.endswith("." + bare):
            return True
    return False


def _services(manifest) -> list[dict]:
    """Every service a manifest declares, at the top and on each canvas, as a flat list."""
    found = []

    def walk(node, depth=0):
        if depth > 6 or not isinstance(node, dict):
            return
        service = node.get("service")
        if isinstance(service, dict):
            found.append(service)
        elif isinstance(service, list):
            found.extend(item for item in service if isinstance(item, dict))
        for value in node.values():
            if isinstance(value, dict):
                walk(value, depth + 1)
            elif isinstance(value, list):
                for item in value:
                    walk(item, depth + 1)

    walk(manifest)
    return found


def declared(manifest) -> dict | None:
    """The authentication a manifest declares: `kind`, `endpoint` and `profile`, or None when it declares none."""
    for service in _services(manifest):
        kinds = [service.get("@type"), service.get("type"), service.get("profile")]
        name = next((k for k in kinds if isinstance(k, str) and k in AUTH_KINDS), None)
        if name is None:
            continue
        endpoint = service.get("@id") or service.get("id")
        if not isinstance(endpoint, str) or not endpoint:
            continue
        return {"kind": AUTH_KINDS[name], "endpoint": endpoint, "profile": name}
    return None


def headers_for(url: str, auth: dict | None, secret: str | None, known: list[str] | None = None) -> dict:
    """The header a request to `url` would carry, or nothing when it may not carry one.

    Nothing is sent when the manifest declares no authentication, because a session is only ever carried where the
    archive asked for one. A public source raises `PublicSource` whatever the manifest says: a declaration there
    does not make the source private."""
    if auth is None or not secret:
        return {}
    if public_host(url, known):
        raise PublicSource(f"{host_of(url)} is a source this toolkit reads without a credential: no session is sent")
    name = HEADERS.get(auth.get("kind", ""), "")
    if not name:
        return {}
    if auth["kind"] == "cookie":
        return {name: secret}
    if auth["kind"] == "token":
        return {name: f"Bearer {secret}"}
    return {name: f"Basic {secret}"}


def cookie_for(path, host: str) -> tuple[str, str]:
    """`name=value` of the cookies in a Netscape file whose domain is `host` or a parent of it, and why there is none.

    A cookie is only ever offered to the domain that set it: a session for one archive is not a session for another,
    and a manifest that names another host must not be able to pull it out. A bare `Cookie:` line names no domain at
    all, so it is refused rather than guessed at."""
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    pairs, domains, bare = [], set(), False
    for line in text.splitlines():
        raw = line.strip()
        if raw.lower().startswith("cookie:"):
            bare = True
            continue
        if raw.startswith("#HttpOnly_"):
            raw = raw[len("#HttpOnly_"):]  # a browser marks the session cookie HttpOnly; it still belongs to it
        elif not raw or raw.startswith("#"):
            continue
        fields = raw.split("\t")
        if len(fields) < 7 or not fields[5]:
            continue
        domain = fields[0].lstrip(".").lower()
        domains.add(domain)
        if host == domain or host.endswith("." + domain):
            pairs.append(f"{fields[5]}={fields[6]}")
    if pairs:
        return "; ".join(pairs), ""
    if bare and not domains:
        return "", f"the cookie file names no domain, so no cookie is offered to {host}"
    return "", (f"the cookie file holds no cookie for {host}: it holds {', '.join(sorted(domains))}" if domains
                else "the cookie file holds no cookie")


def redact(text: str, secret: str | None) -> str:
    """The same line with the secret taken out: what a run writes down about a session that was carried."""
    if not secret:
        return text
    return str(text).replace(secret, MASK)


def run(args, _client) -> int:
    path = Path(args.manifest)
    if not path.is_file():
        print(f"gwt-fetch manifest-auth: not a file: {path}", file=sys.stderr)
        return 2
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"gwt-fetch manifest-auth: {path}: {exc}", file=sys.stderr)
        return 2
    auth = declared(manifest)
    url = args.url or (auth or {}).get("endpoint") or ""
    secret, why_not = None, ""
    if args.cookie_file and url:
        secret, why_not = cookie_for(args.cookie_file, host_of(url))
        secret = secret or None
    known = args.public_host or None
    row = {"declared": "yes" if auth else "no", "kind": (auth or {}).get("kind", ""),
           "endpoint": (auth or {}).get("endpoint", ""), "host": host_of(url) if url else "",
           "public": "", "send": "", "header": "", "why": ""}
    if auth is None:
        row.update({"public": "no", "send": "no", "why": "the manifest declares no authentication"})
    elif not url:
        row.update({"public": "", "send": "no", "why": "no address to decide on: pass --url"})
    else:
        public = public_host(url, known)
        row["public"] = "yes" if public else "no"
        try:
            headers = headers_for(url, auth, secret, known)
        except PublicSource as exc:
            row.update({"send": "no", "why": str(exc)})
        else:
            row["header"] = ",".join(sorted(headers)) if headers else ""
            row["send"] = "yes" if headers else "no"
            if not headers:
                row["why"] = (why_not or "no session was given: pass --cookie-file" if not secret
                              else f"the {auth['kind']} declaration names no header this toolkit carries")
    if args.json:
        print(json.dumps([row], ensure_ascii=False))
    else:
        print("\t".join(COLUMNS))
        print("\t".join(row[c] for c in COLUMNS))
    print(redact(f"gwt-fetch manifest-auth: {row['send'] or 'no'} {row['header'] or 'no header'}"
                 f" for {row['host'] or 'no host'}: {row['why']}", secret), file=sys.stderr)
    return 0 if row["send"] == "yes" else 1


COMMANDS = ("manifest-auth",)


def register(sub) -> tuple[str, ...]:
    """Add this command's subparser and answer the names it registered."""
    s = sub.add_parser("manifest-auth", help="what authentication a IIIF manifest declares, and whether it may be sent",
                       description="Read the authentication a manifest declares (a cookie, a token or basic "
                                   "authentication service) and say what header a request would carry. A source the "
                                   "toolkit reads without a credential never gets one, whatever its manifest says. "
                                   "The value of the session is never printed: the row names the header and the "
                                   "endpoint, and any line the run writes about it goes through the redaction. "
                                   "Exit 0 a header would be sent, 1 it would not, 2 error.")
    s.add_argument("--manifest", required=True, metavar="FILE", help="a saved IIIF manifest")
    s.add_argument("--url", help="the address the request would go to (default: the declared endpoint)")
    s.add_argument("--cookie-file", metavar="FILE",
                   help="the session to carry: a cookies file in Netscape format, or a line `Cookie: a=b; c=d`")
    s.add_argument("--public-host", action="append", metavar="HOST",
                   help="a host this toolkit reads without a credential (repeatable); the route catalogue's hosts "
                        "are always included")
    s.add_argument("--json", action="store_true", help="one JSON array on stdout")
    return COMMANDS
