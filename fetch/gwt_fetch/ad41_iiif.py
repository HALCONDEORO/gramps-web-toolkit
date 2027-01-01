"""archives41.fr: one view read straight from the public IIIF endpoint, without a browser.

The archive serves each view from a plain IIIF Image API that answers without a session:
`/iiif/<collection>/<commune>/<cote>//<cote>_<page>.jpg` is the image service, `info.json` sits beside it, and the
view is `<service>/full/max/0/default.jpg`. A reader who needs the margin strip of a page asks for
`region pct:0,0,11,100` and gets the left band without downloading the whole sheet.

Nothing here works around the archive: no session, no cookie, no challenge solved. The client is built with
`stop_on_refusal`, so the first 403 or 429 ends the run with what was asked and what was written, instead of
retrying and getting the reader's address cut off.
"""
from __future__ import annotations

from pathlib import Path

from .net import ArchiveRefused, Client, stream_to

HOST = 'https://www.archives41.fr'
COLLECTION = 'FRAD041_REGPAROI'   # the parish registers, the series this endpoint was first used for
STRIP = 'pct:0,0,11,100'           # the left band of the sheet: the margin a binding hides


def service(collection: str, commune: str, cote: str, page: int) -> str:
    """The IIIF image service of one view, as the archive writes it: the call number twice, then the page."""
    return f'{HOST}/iiif/{collection}/{commune}/{cote}//{cote}_{int(page):04d}.jpg'


def view_url(service_id: str, region: str = 'full', size: str = 'max', quality: str = 'default') -> str:
    """The URL of one view, or of its strip, from the service id."""
    return f'{service_id}/{region}/{size}/0/{quality}.jpg'


def run(args, client=None) -> int:
    client = client or Client(delay=args.delay, stop_on_refusal=True)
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
    row = {'view': f'{args.cote}_{int(args.page):04d}', 'service': service_id, 'url': url,
           'region': region, 'width': width, 'file': str(out), 'bytes': out.stat().st_size if out.exists() else 0}
    if args.json:
        import json
        print(json.dumps(row, ensure_ascii=False))
    else:
        print(f"{row['view']}\t{row['bytes']}\t{row['region']}\t{out}")
    return 0
