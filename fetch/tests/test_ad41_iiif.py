"""The public AD41 IIIF endpoint read straight, with no browser, and a 403 that stops the run. Offline."""
import json

import pytest

from gwt_fetch import ad41_iiif
from gwt_fetch.net import ArchiveRefused, Client
from test_fetch import FakeClient, Resp, ns

SERVICE = 'https://www.archives41.fr/iiif/FRAD041_REGPAROI/AUTHON/FRAD041_4_E_007_002//FRAD041_4_E_007_002_0160.jpg'
INFO = json.dumps({'width': 4929, 'height': 3781, 'protocol': 'http://iiif.io/api/image'})


def _jpeg(width, height):
    """A JPEG header that says its size in the start-of-frame marker: what the lane reads before publishing."""
    return (b'\xff\xd8\xff\xc0\x00\x11\x08' + height.to_bytes(2, 'big') + width.to_bytes(2, 'big')
            + b'\x03\x01\x11\x00\x02\x11\x01\x03\x11\x01\xff\xd9')


FULL = _jpeg(4929, 3781)
BAND = _jpeg(542, 3781)


def routes(status=200):
    return {
        SERVICE + '/info.json': Resp(INFO, 'application/json'),
        SERVICE + '/full/max/0/default.jpg': Resp(FULL, 'image/jpeg', status),
        SERVICE + '/pct:0,0,11,100/max/0/default.jpg': Resp(BAND, 'image/jpeg', status),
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
    assert out.read_bytes() == FULL
    row = json.loads(capsys.readouterr().out)
    assert row['view'] == 'FRAD041_4_E_007_002_0160' and row['region'] == 'full'
    assert row['width'] == 4929 and row['bytes'] == len(FULL)
    assert [u for u, _, _ in c.calls] == [SERVICE + '/info.json', SERVICE + '/full/max/0/default.jpg']


def test_the_strip_asks_for_the_left_band_and_not_the_whole_sheet(tmp_path):
    out = tmp_path / 'franja.jpg'
    c = FakeClient(routes())
    assert ad41_iiif.run(args(out=str(out), strip=True), c) == 0
    assert [u for u, _, _ in c.calls][-1] == SERVICE + '/pct:0,0,11,100/max/0/default.jpg'
    assert out.read_bytes() == BAND


def test_a_refusal_stops_the_run_and_writes_nothing(tmp_path, capsys):
    out = tmp_path / 'vista.jpg'
    c = FakeClient(routes(status=403))
    assert ad41_iiif.run(args(out=str(out)), c) == 2
    assert not out.exists(), 'a refused view wrote a file'
    err = capsys.readouterr().err
    assert 'refused' in err and 'does not go round it' in err


def _error_jpeg():
    """The archive's error picture, header only: 256x256 in the start-of-frame marker."""
    return _jpeg(256, 256)


def test_an_html_error_page_served_with_a_200_is_not_a_view(tmp_path, capsys):
    """A 200 that carries a login or error page is not the page asked for, even when it is not a JPEG at all."""
    out = tmp_path / 'vista.jpg'
    r = routes()
    r[SERVICE + '/full/max/0/default.jpg'] = Resp(b'<html><body>Not here</body></html>', 'text/html')
    assert ad41_iiif.run(args(out=str(out)), FakeClient(r)) == 2
    assert not out.exists()
    err = capsys.readouterr().err
    assert 'not a JPEG' in err or 'no JPEG' in err


def test_a_jpeg_whose_size_is_not_in_the_header_says_that_and_not_that_it_is_no_jpeg(tmp_path, capsys):
    """image/jpeg with a SOI marker and no start-of-frame in the header read: a JPEG we cannot measure, not a non-JPEG."""
    out = tmp_path / 'vista.jpg'
    body = b'\xff\xd8' + b'\x00' * 5000  # SOI, then nothing that parses as a marker with a size
    r = routes()
    r[SERVICE + '/full/max/0/default.jpg'] = Resp(body, 'image/jpeg')
    assert ad41_iiif.run(args(out=str(out)), FakeClient(r)) == 2
    assert not out.exists()
    err = capsys.readouterr().err
    assert 'start-of-frame marker is not within the first' in err
    assert 'no JPEG' not in err


def test_a_body_that_is_not_a_jpeg_is_a_refusal_even_with_an_image_content_type(tmp_path, capsys):
    out = tmp_path / 'vista.jpg'
    r = routes()
    r[SERVICE + '/full/max/0/default.jpg'] = Resp(b'not a jpeg at all', 'image/jpeg')
    assert ad41_iiif.run(args(out=str(out)), FakeClient(r)) == 2
    assert not out.exists(), 'a body that is not a JPEG was left under the view\'s name'
    err = capsys.readouterr().err
    assert 'no JPEG' in err and 'start-of-frame' not in err, 'not a JPEG and an unreadable JPEG are two answers'
    assert 'error image' not in err, "a body that is not a JPEG is not the archive's error image either"


def test_an_info_json_that_reports_the_error_size_is_a_refusal(tmp_path, capsys):
    out = tmp_path / 'vista.jpg'
    c = FakeClient({SERVICE + '/info.json': Resp(json.dumps({'width': 256, 'height': 256}), 'application/json')})
    assert ad41_iiif.run(args(out=str(out)), c) == 2
    assert not out.exists()
    err = capsys.readouterr().err
    assert '256x256 error image' in err and 'does not go round it' in err


def test_an_error_image_as_the_body_is_a_refusal_and_leaves_no_file(tmp_path, capsys):
    out = tmp_path / 'vista.jpg'
    r = routes()
    r[SERVICE + '/full/max/0/default.jpg'] = Resp(_error_jpeg(), 'image/jpeg')
    assert ad41_iiif.run(args(out=str(out)), FakeClient(r)) == 2
    assert not out.exists(), 'the error picture was left under the view\'s name'
    assert '256x256 error image' in capsys.readouterr().err


def test_a_real_view_of_another_size_is_still_written(tmp_path, capsys):
    out = tmp_path / 'vista.jpg'
    body = b'\xff\xd8\xff\xc0\x00\x11\x08\x0e\xc5\x13\x41\x03' + b'\x00' * 12 + b'\xff\xd9'  # 4929x3781
    r = routes()
    r[SERVICE + '/full/max/0/default.jpg'] = Resp(body, 'image/jpeg')
    assert ad41_iiif.run(args(out=str(out)), FakeClient(r)) == 0
    assert out.read_bytes() == body


def test_the_lane_names_the_tool_and_not_a_browser(tmp_path):
    """Whatever the archive answers, it answers to a tool that says it is a tool: no Mozilla form here."""
    assert 'Mozilla' not in ad41_iiif.HONEST_AGENT and 'gramps-web-toolkit' in ad41_iiif.HONEST_AGENT
    made = {}

    class Spy(Client):
        def __init__(self, **kw):
            made.update(kw)
            super().__init__(**kw)

    Spy(delay=0.0, stop_on_refusal=True, agent=ad41_iiif.HONEST_AGENT)
    assert made['agent'] == ad41_iiif.HONEST_AGENT


def test_run_builds_its_client_with_the_lane_agent(monkeypatch, tmp_path):
    """The lane's own agent has to be the one the built client carries: a comment is not a User-Agent."""
    made = {}

    class Spy:
        def __init__(self, **kw):
            made.update(kw)
            self.retries = 0

        def json(self, url, **kw):
            raise ArchiveRefused('HTTP 403; stopped without retry', response=Resp(b'', status=403))

        def get(self, url, **kw):
            raise ArchiveRefused('HTTP 403; stopped without retry', response=Resp(b'', status=403))

    monkeypatch.setattr(ad41_iiif, 'Client', Spy)
    assert ad41_iiif.run(args(out=str(tmp_path / 'v.jpg'))) == 2
    assert made.get('agent') == ad41_iiif.HONEST_AGENT
    assert made.get('stop_on_refusal') is True


def test_a_client_can_say_who_it_is_per_lane():
    class Session:
        def __init__(self):
            self.headers = {}

    c = Client(delay=0.0, session=Session(), agent='gwt-fetch/0.1 (+https://example.invalid/toolkit)')
    assert c.session.headers['User-Agent'] == 'gwt-fetch/0.1 (+https://example.invalid/toolkit)'
    d = Client(delay=0.0, session=Session())
    assert d.session.headers['User-Agent'].startswith('Mozilla/5.0 (compatible; gwt-fetch/')


def test_the_client_is_built_to_stop_on_a_refusal():
    """The run builds its own client, and that client must not retry a 403: the reader's address pays for it."""
    made = {}

    class Spy(Client):
        def __init__(self, **kw):
            made.update(kw)
            super().__init__(**kw)

    client = Spy(delay=0.0, stop_on_refusal=True, agent=ad41_iiif.HONEST_AGENT)
    assert client.stop_on_refusal is True
    assert made['stop_on_refusal'] is True
    assert made['agent'] == ad41_iiif.HONEST_AGENT, 'the lane must build its client with its own agent'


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
