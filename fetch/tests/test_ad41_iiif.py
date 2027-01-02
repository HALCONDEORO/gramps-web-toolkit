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
                ark=None, size='max', only_max=False, out='view.jpg', strip=False, delay=0.0, json=True)
    base.update(kw)
    return ns(**base)


def test_the_service_and_the_view_are_the_urls_the_archive_writes():
    assert ad41_iiif.service('FRAD041_REGPAROI', 'AUTHON', 'FRAD041_4_E_007_002', 160) == SERVICE
    assert ad41_iiif.view_url(SERVICE) == SERVICE + '/full/max/0/default.jpg'
    assert ad41_iiif.view_url(SERVICE, ad41_iiif.STRIP) == SERVICE + '/pct:0,0,11,100/max/0/default.jpg'
    assert ad41_iiif.service('C', 'X', 'Y', 7).endswith('Y_0007.jpg'), 'a short page number keeps its four digits'


def test_the_size_goes_to_the_archive_and_only_max_is_the_one_that_refuses_a_width():
    """A width is a size this endpoint serves: measured on 02/01, `full/800,` answered 200 and 800 px wide. What it
    does not serve is a size that is not IIIF at all, and `--only-max` is the reader asking for nothing but native."""
    assert ad41_iiif.view_url(SERVICE, size='800,') == SERVICE + '/full/800,/0/default.jpg'
    assert ad41_iiif.view_url(SERVICE) == SERVICE + '/full/max/0/default.jpg'
    with pytest.raises(ValueError) as exc:
        ad41_iiif.view_url(SERVICE, size='800,', only_max=True)
    assert 'max' in str(exc.value)


def test_a_width_is_requested_and_written_when_the_reader_asks_for_it(tmp_path, capsys):
    out = tmp_path / 'vista.jpg'
    r = routes()
    r[SERVICE + '/full/800,/0/default.jpg'] = Resp(_jpeg(800, 616), 'image/jpeg')
    c = FakeClient(r)
    assert ad41_iiif.run(args(out=str(out), size='800,'), c) == 0
    assert [u for u, _, _ in c.calls][-1] == SERVICE + '/full/800,/0/default.jpg'
    assert ad41_iiif.jpeg_size(out) == (800, 616), 'la vista guardada es la de 800 px que se pidio'


def test_only_max_refuses_a_width_before_asking_the_archive(tmp_path, capsys):
    out = tmp_path / 'vista.jpg'
    c = FakeClient(routes())
    assert ad41_iiif.run(args(out=str(out), size='800,', only_max=True), c) == 2
    assert c.calls == [], '--only-max refuses the width instead of sending it'
    assert not out.exists()
    assert 'max' in capsys.readouterr().err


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


# ---------------------------------------------------------------- the ark lane

ARK = 'vtaDEMO0000000001'
DEMO = ('https://www.archives41.fr/iiif/FRAD041_DEMO/DEMO_VILLE/FRAD041_DEMO_000_001/'
        'FRAD041_DEMO_000_001_%04d.JPG')


def manifest(n=3):
    """A register's manifest as the archive serves it: one canvas per view, its label, and the image service."""
    canvases = [{'@id': f'{ad41_iiif.ARK}{ARK}/canvas/0/{i}', 'label': f'Image {i} sur {n}',
                 'images': [{'resource': {'@type': 'dctypes:Image', 'service': {'@id': DEMO % i,
                                                                              'profile': 'http://iiif.io/api/image/2/level1.json'}}}]}
                for i in range(1, n + 1)]
    return {'@type': 'sc:Manifest', 'label': 'Baptêmes (démo)', 'sequences': [{'canvases': canvases}]}


def ark_routes(n=3):
    routes = {ad41_iiif.manifest_url(ARK): Resp(json.dumps(manifest(n)), 'application/json')}
    for i in range(1, n + 1):
        routes[DEMO % i + '/info.json'] = Resp(json.dumps({'width': 1802, 'height': 2297}), 'application/json')
        routes[DEMO % i + '/full/max/0/default.jpg'] = Resp(FULL, 'image/jpeg')
        routes[DEMO % i + '/pct:0,0,11,100/max/0/default.jpg'] = Resp(BAND, 'image/jpeg')
    return routes


def test_the_ark_forms_a_reader_has_in_hand_are_read_and_another_string_is_not():
    assert ad41_iiif.ark_parts('vtaDEMO0000000001') == ('vtaDEMO0000000001', None)
    assert ad41_iiif.ark_parts('ark:/57457/vtaDEMO0000000001/canvas/0/17') == ('vtaDEMO0000000001', 17)
    assert ad41_iiif.ark_parts('https://www.archives41.fr/ark:/57457/vtaDEMO0000000001/canvas/0/9/') == \
        ('vtaDEMO0000000001', 9)
    with pytest.raises(ValueError):
        ad41_iiif.ark_parts('https://example.invalid/ark:/57457/not-an-ark')


def test_an_ark_that_names_a_view_takes_its_service_from_the_manifest(tmp_path, capsys):
    """No call number and no commune: the manifest says which image service belongs to view 2."""
    out = tmp_path / 'vista.jpg'
    c = FakeClient(ark_routes())
    assert ad41_iiif.run(args(ark=f'{ARK}/canvas/0/2', cote=None, commune=None, page=None, out=str(out)), c) == 0
    assert out.read_bytes() == FULL
    row = json.loads(capsys.readouterr().out)
    assert row['ark'] == ARK and row['vista'] == 2 and row['vistas'] == 3
    assert row['service'] == DEMO % 2
    assert row['view'] == 'FRAD041_DEMO_000_001_0002.JPG', 'el identificador estable, no la etiqueta del canvas'
    assert row['label'] == 'Image 2 sur 3'
    assert [u for u, _, _ in c.calls] == [ad41_iiif.manifest_url(ARK), DEMO % 2 + '/info.json',
                                          DEMO % 2 + '/full/max/0/default.jpg']


def test_an_ark_that_stops_at_the_register_is_the_cover_and_costs_no_image_request(tmp_path, capsys):
    """The real case: an ark that resolves to the register lands on view 1, which is the cover, not the act."""
    out = tmp_path / 'vista.jpg'
    c = FakeClient(ark_routes())
    assert ad41_iiif.run(args(ark=ARK, cote=None, commune=None, page=None, out=str(out)), c) == 2
    assert not out.exists()
    assert [u for u, _, _ in c.calls] == [ad41_iiif.manifest_url(ARK)], 'the image was asked for anyway'
    err = capsys.readouterr().err
    assert 'is the first view, which is usually the cover' in err and 'canvas/0/<view>' in err


def test_an_ark_with_a_page_picks_that_view_of_the_register(tmp_path, capsys):
    out = tmp_path / 'vista.jpg'
    c = FakeClient(ark_routes())
    assert ad41_iiif.run(args(ark=ARK, cote=None, commune=None, page=3, out=str(out)), c) == 0
    row = json.loads(capsys.readouterr().out)
    assert row['vista'] == 3 and row['service'] == DEMO % 3


def test_a_view_past_the_end_says_how_many_the_register_has(tmp_path, capsys):
    out = tmp_path / 'vista.jpg'
    c = FakeClient(ark_routes())
    assert ad41_iiif.run(args(ark=ARK, cote=None, commune=None, page=9, out=str(out)), c) == 2
    assert not out.exists()
    assert 'the register has 3 views' in capsys.readouterr().err


def test_an_ark_and_a_call_number_together_are_two_answers_and_neither_is_taken(tmp_path, capsys):
    out = tmp_path / 'vista.jpg'
    c = FakeClient(ark_routes())
    assert ad41_iiif.run(args(ark=f'{ARK}/canvas/0/2', out=str(out)), c) == 2
    assert c.calls == [] and not out.exists()
    assert 'not both' in capsys.readouterr().err


def test_a_string_that_is_not_an_ark_is_refused_before_anything_is_asked(tmp_path, capsys):
    out = tmp_path / 'vista.jpg'
    c = FakeClient(ark_routes())
    assert ad41_iiif.run(args(ark='https://example.invalid/ark:/57457/x', cote=None, commune=None, page=None,
                             out=str(out)), c) == 2
    assert c.calls == [] and not out.exists()
    assert 'is not an ark' in capsys.readouterr().err


def test_no_ark_and_an_incomplete_call_number_says_what_is_missing(tmp_path, capsys):
    out = tmp_path / 'vista.jpg'
    c = FakeClient(routes())
    assert ad41_iiif.run(args(cote=None, commune=None, out=str(out)), c) == 2
    assert c.calls == []
    err = capsys.readouterr().err
    assert '--cote' in err and '--commune' in err and 'or --ark' in err


def test_a_manifest_whose_view_has_no_image_service_is_not_read_as_a_view(tmp_path, capsys):
    broken = manifest()
    del broken['sequences'][0]['canvases'][1]['images']
    c = FakeClient({ad41_iiif.manifest_url(ARK): Resp(json.dumps(broken), 'application/json')})
    assert ad41_iiif.run(args(ark=f'{ARK}/canvas/0/2', cote=None, commune=None, out=str(tmp_path / 'v.jpg')), c) == 2
    assert 'has no image service' in capsys.readouterr().err
