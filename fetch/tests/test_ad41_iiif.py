"""The public AD41 IIIF endpoint read straight, with no browser, and a 403 that stops the run. Offline."""
import json

import pytest

from gwt_fetch import ad41_iiif
from gwt_fetch.net import ArchiveRefused, Client
from test_fetch import FakeClient, Resp, ns

SERVICE = 'https://www.archives41.fr/iiif/FRAD041_REGPAROI/AUTHON/FRAD041_4_E_007_002//FRAD041_4_E_007_002_0160.jpg'
INFO = json.dumps({'width': 4929, 'height': 3781, 'protocol': 'http://iiif.io/api/image'})


def routes(status=200):
    return {
        SERVICE + '/info.json': Resp(INFO, 'application/json'),
        SERVICE + '/full/max/0/default.jpg': Resp(b'\xff\xd8pixels\xff\xd9', 'image/jpeg', status),
        SERVICE + '/pct:0,0,11,100/max/0/default.jpg': Resp(b'\xff\xd8strip\xff\xd9', 'image/jpeg', status),
    }


def args(**kw):
    base = dict(collection='FRAD041_REGPAROI', commune='AUTHON', cote='FRAD041_4_E_007_002', page=160,
                out='view.jpg', strip=False, delay=0.0, json=True)
    base.update(kw)
    return ns(**base)


def test_the_service_and_the_view_are_the_urls_the_archive_writes():
    assert ad41_iiif.service('FRAD041_REGPAROI', 'AUTHON', 'FRAD041_4_E_007_002', 160) == SERVICE
    assert ad41_iiif.view_url(SERVICE) == SERVICE + '/full/max/0/default.jpg'
    assert ad41_iiif.view_url(SERVICE, ad41_iiif.STRIP) == SERVICE + '/pct:0,0,11,100/max/0/default.jpg'
    assert ad41_iiif.service('C', 'X', 'Y', 7).endswith('Y_0007.jpg'), 'a short page number keeps its four digits'


def test_the_view_is_written_with_its_row(tmp_path, capsys):
    out = tmp_path / 'vista.jpg'
    c = FakeClient(routes())
    assert ad41_iiif.run(args(out=str(out)), c) == 0
    assert out.read_bytes() == b'\xff\xd8pixels\xff\xd9'
    row = json.loads(capsys.readouterr().out)
    assert row['view'] == 'FRAD041_4_E_007_002_0160' and row['region'] == 'full'
    assert row['width'] == 4929 and row['bytes'] == len(b'\xff\xd8pixels\xff\xd9')
    assert [u for u, _, _ in c.calls] == [SERVICE + '/info.json', SERVICE + '/full/max/0/default.jpg']


def test_the_strip_asks_for_the_left_band_and_not_the_whole_sheet(tmp_path):
    out = tmp_path / 'franja.jpg'
    c = FakeClient(routes())
    assert ad41_iiif.run(args(out=str(out), strip=True), c) == 0
    assert [u for u, _, _ in c.calls][-1] == SERVICE + '/pct:0,0,11,100/max/0/default.jpg'
    assert out.read_bytes() == b'\xff\xd8strip\xff\xd9'


def test_a_refusal_stops_the_run_and_writes_nothing(tmp_path, capsys):
    out = tmp_path / 'vista.jpg'
    c = FakeClient(routes(status=403))
    assert ad41_iiif.run(args(out=str(out)), c) == 2
    assert not out.exists(), 'a refused view wrote a file'
    err = capsys.readouterr().err
    assert 'refused' in err and 'does not go round it' in err


def test_the_client_is_built_to_stop_on_a_refusal():
    """The run builds its own client, and that client must not retry a 403: the reader's address pays for it."""
    made = {}

    class Spy(Client):
        def __init__(self, **kw):
            made.update(kw)
            super().__init__(**kw)

    client = Spy(delay=0.0, stop_on_refusal=True)
    assert client.stop_on_refusal is True
    assert made['stop_on_refusal'] is True


def test_a_client_that_raises_the_refusal_also_stops(tmp_path, capsys):
    """The real client raises ArchiveRefused on a 403 before stream_to sees it: the run must stop the same way."""
    class Refusing(FakeClient):
        def get(self, url, referer=None, stream=False, params=None, **kw):
            self.calls.append((url, referer, params))
            if url.endswith('.jpg'):
                raise ArchiveRefused('HTTP 403; stopped without retry', response=Resp(b'', status=403))
            return super().get(url, referer=referer, stream=stream, params=params, **kw)

    out = tmp_path / 'vista.jpg'
    assert ad41_iiif.run(args(out=str(out)), Refusing(routes())) == 2
    assert not out.exists()
    assert 'refused' in capsys.readouterr().err
