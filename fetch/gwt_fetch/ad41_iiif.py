"""archives41.fr: one view read straight from the public IIIF endpoint, without a browser.

The archive serves each view from a plain IIIF Image API: `/iiif/<collection>/<commune>/<cote>//<cote>_<page>.jpg`
is the image service, `info.json` sits beside it, and the view is `<service>/full/max/0/default.jpg`. A reader who
needs the margin strip of a page asks for `region pct:0,0,11,100` and gets the left band without downloading the
whole sheet.

Nothing here works around the archive: no session, no cookie, no challenge solved, no Referer. This lane names
itself in the User-Agent (`HONEST_AGENT`, no `Mozilla/5.0` prefix) so that whatever the archive answers, it answers
to a tool that says it is a tool; the client is built with `stop_on_refusal`, so the first 403 or 429 ends the run
with what was asked and what was written instead of retrying and getting the reader's address cut off.

An ark is the address the viewer itself shows, and it is not always the address of a view: `<ark>` names the
register and lands on its first view, which is the cover, while `<ark>/canvas/0/17` names view 17. `--ark` reads
the register's manifest, takes the IIIF service of the view the reader named from the manifest itself (so the call
number and the commune never have to be translated by hand), and refuses an ark that stops at the register before
any image is asked for.

A width is a size this endpoint serves: `full/800,` answers 200 with an 800 px wide view, and the manifest's own
Image Service declares IIIF level 1, which includes sizes by width. What answers 404 is a size that is not IIIF
(`full/800/`, without the comma), and what answers 403 to everything is a burst of requests: the archive cuts by
rate, not by size, so probes of it are spaced. `--only-max` is for a reader who wants the native size and nothing
else; it is opt-in, and the default sends the size asked for.

The archive answers some requests with its 256x256 error JPEG (the same one the viewer serves for a 404). That
picture is a refusal, not a view: a 256x256 body, or an `info.json` that reports that size, ends the run with
nothing published, because a placeholder saved under the page's name is worse than a missing file.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from .net import ArchiveRefused, Client, stream_to

HOST = 'https://www.archives41.fr'
MAX_ONLY = ('max',)               # what --only-max accepts: the view at its native size and nothing else
COLLECTION = 'FRAD041_REGPAROI'   # the parish registers, the series this endpoint was first used for
STRIP = 'pct:0,0,11,100'           # the left band of the sheet: the margin a binding hides
ERROR_IMAGE = (256, 256)           # the JPEG the archive serves for a 404: a refusal, never a view
ARK = 'https://www.archives41.fr/ark:/57457/'
ARK_SHAPE = re.compile(r'^(?:https?://(?:www\.)?archives41\.fr)?/?'
                       r'(?:ark:/57457/)?(vta[A-Za-z0-9]+)(?:/canvas/0/(\d+))?/?$')
HONEST_AGENT = 'gwt-fetch/0.1 (+https://github.com/GeiserX/gramps-web-toolkit)'
HEADER = 1 << 18                  # the bytes read to find the size: an EXIF block is large, a SOF is not
SOF_MARKERS = frozenset({0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF})


def service(collection: str, commune: str, cote: str, page: int) -> str:
    """The IIIF image service of one view, as the archive writes it: the call number twice, then the page."""
    return f'{HOST}/iiif/{collection}/{commune}/{cote}//{cote}_{int(page):04d}.jpg'


def view_url(service_id: str, region: str = 'full', size: str = 'max', quality: str = 'default',
             only_max: bool = False) -> str:
    """The URL of one view, or of its strip, from the service id.

    The size goes to the archive as the reader wrote it: this endpoint serves a width (`full/800,` answered 200 and
    800 px wide, measured on 02/01) as well as `max`. What it does not serve is a size that is not IIIF at all
    (`full/800/`, with no comma, answers 404), which reads like a page that does not exist when the page is fine.
    `only_max` is the reader asking for the native size and nothing else: then a width is refused here instead of
    being sent."""
    if only_max and size not in MAX_ONLY:
        raise ValueError(f'{size!r} is not max: --only-max asks for the view at its native size, so the size has '
                         f'to be max, and a width is refused here instead of sent')
    return f'{service_id}/{region}/{size}/0/{quality}.jpg'


def ark_parts(value: str) -> tuple[str, int | None]:
    """The ark's name and, when the reader pasted the address of a view, its one-based position.

    A bare `vta...` and the viewer's `.../ark:/57457/vta.../canvas/0/17` are the two forms a reader has in hand;
    anything else is refused here, before a request is spent on it."""
    text = (value or '').strip()
    m = ARK_SHAPE.match(text)
    if not m:
        raise ValueError(f'{text!r} is not an ark: an ark is vta... as the viewer shows it, or the whole '
                         f'{ARK}vta.../canvas/0/<view> address')
    at = m.group(2)
    return m.group(1), int(at) if at else None


def manifest_url(ark: str) -> str:
    """The register's Presentation 2 manifest: the one public answer that names every view and its image service."""
    return f'{ARK}{ark}/manifest'


def view_of(manifest, position: int) -> dict:
    """The view at a one-based position, with the IIIF service the manifest itself gives for it.

    The service is taken from the canvas and never built from a call number: the manifest is the archive saying
    which image belongs to which view, and a path this tool assembled is a guess about the same thing."""
    canvases = ((manifest or {}).get('sequences') or [{}])[0].get('canvases') or []
    if not canvases:
        raise ValueError('the manifest lists no views')
    if not 1 <= position <= len(canvases):
        raise ValueError(f'the register has {len(canvases)} views, and view {position} is not one of them')
    canvas = canvases[position - 1] or {}
    images = canvas.get('images') or []
    resource = (images[0] or {}).get('resource') if images else None
    service = resource.get('service') if isinstance(resource, dict) else None
    if isinstance(service, list):
        service = service[0] if service else None
    sid = service.get('@id') if isinstance(service, dict) else (service if isinstance(service, str) else None)
    if not sid:
        raise ValueError(f'view {position} of the manifest has no image service')
    return {'vista': position, 'vistas': len(canvases), 'label': str(canvas.get('label') or ''), 'service': sid}


def _on_the_cover(ark: str, total: int) -> int:
    print(f'gwt-fetch ad41-iiif: {ark} is the register ({total or "no"} views), not one view, and the view it lands '
          f'on is the first view, which is usually the cover. Nothing requested: give the address of the view as the '
          f'viewer shows it '
          f'({ARK}{ark}/canvas/0/<view>) or --page <view>', file=__import__('sys').stderr)
    return 2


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


def _resolved(args, client):
    """(service id, row fields) for the lane the reader asked for, or (None, exit code) when it cannot be read."""
    ark = getattr(args, 'ark', None)
    if ark and (getattr(args, 'cote', None) or getattr(args, 'commune', None)):
        print('gwt-fetch ad41-iiif: --ark reads the call number and the view from the archive itself; give --ark or '
              '--cote/--commune/--page, not both. Nothing requested', file=sys.stderr)
        return None, 2
    if not ark:
        missing = [k for k in ('cote', 'commune', 'page') if getattr(args, k, None) in (None, '')]
        if missing:
            print(f'gwt-fetch ad41-iiif: {" and ".join("--" + m for m in missing)} needed, or --ark. Nothing requested',
                  file=sys.stderr)
            return None, 2
        return service(args.collection, args.commune, args.cote, args.page), {}
    try:
        name, at = ark_parts(ark)
    except ValueError as exc:
        print(f'gwt-fetch ad41-iiif: {exc}. Nothing requested', file=sys.stderr)
        return None, 2
    try:
        manifest = client.json(manifest_url(name))
    except ArchiveRefused as exc:
        print(f'gwt-fetch ad41-iiif: {exc}. Nothing requested: the archive refused, and this command does not go '
              f'round it', file=sys.stderr)
        return None, 2
    except Exception as exc:  # a broken manifest fails this view, not the run
        print(f'gwt-fetch ad41-iiif: {manifest_url(name)}: {exc.__class__.__name__}: {exc}', file=sys.stderr)
        return None, 2
    wanted = at if at is not None else getattr(args, 'page', None)
    if wanted is None:
        canvases = ((manifest or {}).get('sequences') or [{}])[0].get('canvases') or []
        return None, _on_the_cover(name, len(canvases))
    try:
        view = view_of(manifest, int(wanted))
    except ValueError as exc:
        print(f'gwt-fetch ad41-iiif: {exc}. Nothing requested', file=sys.stderr)
        return None, 2
    return view['service'], {'ark': name, 'vista': view['vista'], 'vistas': view['vistas'], 'label': view['label']}


def run(args, client=None) -> int:
    client = client or Client(delay=args.delay, stop_on_refusal=True, agent=HONEST_AGENT)
    service_id, extra = _resolved(args, client)
    if service_id is None:
        return extra
    region = STRIP if args.strip else 'full'
    try:
        url = view_url(service_id, region, getattr(args, 'size', 'max'),
                       only_max=getattr(args, 'only_max', False))
    except ValueError as exc:
        print(f'gwt-fetch ad41-iiif: {exc}', file=__import__('sys').stderr)
        return 2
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
    name = service_id.rsplit('/', 1)[-1] if extra else f'{args.cote}_{int(args.page):04d}'
    row = {'view': name, 'service': service_id, 'url': url, 'region': region, 'width': width,
           'file': str(out), 'bytes': out.stat().st_size if out.exists() else 0}
    row.update(extra)
    if args.json:
        import json
        print(json.dumps(row, ensure_ascii=False))
    else:
        print(f"{row['view']}\t{row['bytes']}\t{row['region']}\t{out}")
    return 0
