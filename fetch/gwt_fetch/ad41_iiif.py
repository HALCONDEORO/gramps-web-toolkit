"""archives41.fr: one view read straight from the public IIIF endpoint, without a browser.

The archive serves each view from a plain IIIF Image API: `/iiif/<collection>/<commune>/<cote>//<cote>_<page>.jpg`
is the image service, `info.json` sits beside it, and the view is `<service>/full/max/0/default.jpg`. A reader who
needs the margin strip of a page asks for `region pct:0,0,11,100` and gets the left band without downloading the
whole sheet.

Nothing here works around the archive: no session, no cookie, no challenge solved, no Referer. This lane names
itself in the User-Agent (`HONEST_AGENT`, no `Mozilla/5.0` prefix) so that whatever the archive answers, it answers
to a tool that says it is a tool; the client is built with `stop_on_refusal`, so the first 403 or 429 ends the run
with what was asked and what was written instead of retrying and getting the reader's address cut off.

The archive answers some requests with its 256x256 error JPEG (the same one the viewer serves for a 404). That
picture is a refusal, not a view: a 256x256 body, or an `info.json` that reports that size, ends the run with
nothing published, because a placeholder saved under the page's name is worse than a missing file.
"""
from __future__ import annotations

from pathlib import Path

from .net import ArchiveRefused, Client, stream_to

HOST = 'https://www.archives41.fr'
COLLECTION = 'FRAD041_REGPAROI'   # the parish registers, the series this endpoint was first used for
STRIP = 'pct:0,0,11,100'           # the left band of the sheet: the margin a binding hides
ERROR_IMAGE = (256, 256)           # the JPEG the archive serves for a 404: a refusal, never a view
HONEST_AGENT = 'gwt-fetch/0.1 (+https://github.com/GeiserX/gramps-web-toolkit)'
HEADER = 1 << 18                  # the bytes read to find the size: an EXIF block is large, a SOF is not
SOF_MARKERS = frozenset({0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF})


def service(collection: str, commune: str, cote: str, page: int) -> str:
    """The IIIF image service of one view, as the archive writes it: the call number twice, then the page."""
    return f'{HOST}/iiif/{collection}/{commune}/{cote}//{cote}_{int(page):04d}.jpg'


def view_url(service_id: str, region: str = 'full', size: str = 'max', quality: str = 'default') -> str:
    """The URL of one view, or of its strip, from the service id."""
    return f'{service_id}/{region}/{size}/0/{quality}.jpg'


def looks_like_jpeg(path) -> bool:
    """Whether the file starts with a JPEG's SOI marker: what arrived, before asking how big it is."""
    with open(path, 'rb') as fh:
        return fh.read(2) == b'\xff\xd8'


def jpeg_size(path) -> tuple[int, int] | None:
    """(width, height) from a JPEG's start-of-frame marker, or None when the marker is not within the header read.

    None here means "a JPEG whose size I could not read", not "not a JPEG": the two are told apart by the caller,
    because they are two different answers to give a reader."""
    with open(path, 'rb') as fh:
        data = fh.read(HEADER)
    if not data.startswith(b'\xff\xd8'):
        return None
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        if marker == 0xD9:
            return None
        length = int.from_bytes(data[i + 2:i + 4], 'big')
        if marker in SOF_MARKERS:
            return (int.from_bytes(data[i + 7:i + 9], 'big'), int.from_bytes(data[i + 5:i + 7], 'big'))
        if length < 2:
            return None
        i += 2 + length
    return None


def _refused(what: str) -> int:
    print(f'gwt-fetch ad41-iiif: {what}. Nothing written: the archive answered with its {ERROR_IMAGE[0]}x'
          f'{ERROR_IMAGE[1]} error image, not the page asked for, and this command does not go round it',
          file=__import__('sys').stderr)
    return 2


def _not_a_view(what: str) -> int:
    print(f'gwt-fetch ad41-iiif: {what}. Nothing written: what arrived is not the page asked for, and this command '
          f'does not go round it', file=__import__('sys').stderr)
    return 2


def run(args, client=None) -> int:
    client = client or Client(delay=args.delay, stop_on_refusal=True, agent=HONEST_AGENT)
    service_id = service(args.collection, args.commune, args.cote, args.page)
    region = STRIP if args.strip else 'full'
    url = view_url(service_id, region)
    try:
        info = client.json(f'{service_id}/info.json')
    except ArchiveRefused as exc:
        print(f'gwt-fetch ad41-iiif: {exc}. Nothing written: the archive refused, and this command does not go round it',
              file=__import__('sys').stderr)
        return 2
    except Exception as exc:  # a missing view or a broken info.json fails this view, not the run
        print(f'gwt-fetch ad41-iiif: {service_id}/info.json: {exc.__class__.__name__}: {exc}', file=__import__('sys').stderr)
        return 2
    width = info.get('width') if isinstance(info, dict) else None
    if isinstance(info, dict) and (width, info.get('height')) == ERROR_IMAGE:
        return _refused(f'{service_id}/info.json reports {ERROR_IMAGE[0]}x{ERROR_IMAGE[1]}')
    out = Path(args.out)
    try:
        answer = stream_to(client, url, out)
    except ArchiveRefused as exc:
        print(f'gwt-fetch ad41-iiif: {exc}. Nothing written: the archive refused, and this command does not go round it',
              file=__import__('sys').stderr)
        return 2
    if answer is not None and answer.status_code in (403, 429):
        print(f'gwt-fetch ad41-iiif: HTTP {answer.status_code} on {url}. Nothing written: the archive refused, and '
              f'this command does not go round it', file=__import__('sys').stderr)
        return 2
    problem = None  # (is it the archive's error image, what to tell the reader)
    if not out.exists() or not looks_like_jpeg(out):
        problem = (False, f'{url} answered with no JPEG (Content-Type {answer.headers.get("Content-Type") or "none"})')
    else:
        size = jpeg_size(out)
        if size is None:
            problem = (False, f'{url} arrived as a JPEG whose start-of-frame marker is not within the first '
                              f'{HEADER // 1024} KB, so its size cannot be checked')
        elif size == ERROR_IMAGE:
            problem = (True, f'the body of {url} is {ERROR_IMAGE[0]}x{ERROR_IMAGE[1]}')
    if problem:
        out.unlink(missing_ok=True)
        error_image, why = problem
        return _refused(why) if error_image else _not_a_view(why)
    row = {'view': f'{args.cote}_{int(args.page):04d}', 'service': service_id, 'url': url,
           'region': region, 'width': width, 'file': str(out), 'bytes': out.stat().st_size if out.exists() else 0}
    if args.json:
        import json
        print(json.dumps(row, ensure_ascii=False))
    else:
        print(f"{row['view']}\t{row['bytes']}\t{row['region']}\t{out}")
    return 0
