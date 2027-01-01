"""One polite HTTP client: a fixed identity, a per-host delay, and retries on 429/5xx."""
from __future__ import annotations

import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

import requests
from . import pace

# Some portals (Antenati) refuse a user agent that does not start with "Mozilla/5.0";
# the "compatible" form still names the tool honestly.
USER_AGENT = "Mozilla/5.0 (compatible; gwt-fetch/0.1; +https://github.com/GeiserX/gramps-web-toolkit)"
RETRY_STATUS = {429, 500, 502, 503, 504}

# A view is one page, not a film: past this many bytes what is arriving is not the page that was asked for,
# and half of it saved under the page's name is worse than a refusal that says the size.
MAX_VIEW_BYTES = 64 << 20


def _close(response) -> None:
    """Let a response go, whether or not it is a real one: a stub in a test has no socket to close."""
    close = getattr(response, "close", None)
    if close is not None:
        close()


class ViewTooLarge(Exception):
    """A view over the cap: nothing is published, and the run says how many bytes it had before it stopped."""

    def __init__(self, url: str, seen: int, cap: int):
        self.url, self.seen, self.cap = url, seen, cap
        super().__init__(f"{url}: {seen} bytes and still arriving, over the {cap} bytes a view may take")


class ArchiveRefused(requests.HTTPError):
    """A batch must stop on a source refusal when strict mode is requested."""


AD37_HOST = "archives.touraine.fr"
AD37_BLOCK = ("AD37 answered HTTP 403: a deliberate block by the archive, not a fault. Do not retry, and do not "
              "change the User-Agent, the network route or the browser to get past it: stop and wait hours")


def is_ad37_refusal(url: str, status: int) -> bool:
    return status == 403 and urlsplit(url).hostname == AD37_HOST


class Client:
    def __init__(self, delay: float = 1.0, retries: int = 4, timeout: float = 60.0, session=None, *,
                 stop_on_refusal: bool = False, agent: str | None = None):
        self.delay = delay
        self.retries = retries
        self.timeout = timeout
        self.stop_on_refusal = stop_on_refusal
        self.session = session or requests.Session()
        # a lane whose archive serves tools and browsers differently says so with its own agent, and the default
        # keeps the "Mozilla/5.0 (compatible; ...)" form that the portals needing it have documented
        self.session.headers["User-Agent"] = agent or USER_AGENT

    def _wait(self, url: str) -> None:
        """The gap this client keeps, and the one the host remembers: two readers are still one address."""
        host = urlsplit(url).netloc
        if self.delay > 0:  # one gap per host, on disk, so two readers do not add their rhythm as if they were one
            pace.wait_for(host, self.delay, clock=time.monotonic, sleep=time.sleep)

    def get(self, url: str, *, referer: str | None = None, stream: bool = False, **kw) -> requests.Response:
        headers = dict(kw.pop("headers", {}) or {})
        if referer:
            headers.setdefault("Referer", referer)
        backoff = max(self.delay, 2.0)
        for attempt in range(self.retries + 1):
            self._wait(url)
            try:
                r = self.session.get(url, headers=headers, timeout=self.timeout, stream=stream, **kw)
            except (requests.ConnectionError, requests.Timeout) as e:
                if attempt == self.retries:
                    raise
                print(f"gwt-fetch: {e.__class__.__name__} on {url}, retrying in {backoff:.0f}s", file=sys.stderr)
                time.sleep(backoff)
                backoff *= 2
                continue
            if is_ad37_refusal(url, r.status_code):
                r.close()
                raise ArchiveRefused(f"{AD37_BLOCK} ({url})", response=r)
            if self.stop_on_refusal and r.status_code in {403, 429}:
                r.close()
                raise ArchiveRefused(f"HTTP {r.status_code} on {url}; stopped without retry", response=r)
            if r.status_code in RETRY_STATUS and attempt < self.retries:
                wait = _retry_after(r) or backoff
                print(f"gwt-fetch: HTTP {r.status_code} on {url}, retrying in {wait:.0f}s", file=sys.stderr)
                r.close()
                time.sleep(wait)
                backoff *= 2
                continue
            return r
        return r  # pragma: no cover

    def json(self, url: str, **kw):
        r = self.get(url, headers={"Accept": "application/json, application/ld+json"}, **kw)
        r.raise_for_status()
        return r.json()

    def text(self, url: str, **kw) -> str:
        r = self.get(url, **kw)
        r.raise_for_status()
        return r.text


def stream_to(client, url: str, path: Path, *, referer: str | None = None, cap: int = MAX_VIEW_BYTES,
              chunk: int = 1 << 16) -> requests.Response:
    """Write one view into `path`, picking up a part that is already there with a Range request.

    A stream that drops keeps what arrived: the next attempt asks for the rest
    (`Range: bytes=<have>-`) and appends it, so a page that took minutes to arrive is not asked for
    from the start. A server that answers 200 has ignored the range, and the file starts again, since
    appending a whole view to half of it would publish a page twice over. A 416 says the part already
    holds the whole view. Past `cap` the run stops with ViewTooLarge and the part stays, so the next
    run resumes it instead of saving a page that was never whole. The response is returned for the
    caller to judge its status and type; the file is written only when it was ok and is not text.
    """
    path = Path(path)
    tries = getattr(client, "retries", 0)
    for attempt in range(tries + 1):
        have = path.stat().st_size if path.exists() else 0
        headers = {"Range": f"bytes={have}-"} if have else {}
        try:
            r = client.get(url, referer=referer, stream=True, headers=headers)
        except (requests.ConnectionError, requests.Timeout):
            if attempt == tries:
                raise
            continue
        if have and r.status_code == 416:  # the part is the whole view already
            _close(r)
            return r
        if not r.ok or r.headers.get("Content-Type", "").startswith("text/"):
            _close(r)
            return r
        if have and r.status_code == 200:  # the range was ignored: this body is the whole view
            have = 0
            path.unlink(missing_ok=True)
        seen = have
        try:
            with open(path, "ab" if have else "wb") as f:
                for piece in r.iter_content(chunk):
                    seen += len(piece)
                    if seen > cap:
                        raise ViewTooLarge(url, seen, cap)
                    f.write(piece)
        except (requests.ConnectionError, requests.Timeout, requests.exceptions.ChunkedEncodingError) as e:
            if attempt == tries:
                raise
            print(f"gwt-fetch: {e.__class__.__name__} at {seen} bytes of {url}, asking for the rest",
                  file=sys.stderr)
            continue
        finally:
            _close(r)
        return r
    return r  # pragma: no cover

def _retry_after(r) -> float | None:
    v = r.headers.get("Retry-After", "")
    return min(float(v), 300.0) if v.isdigit() else None
