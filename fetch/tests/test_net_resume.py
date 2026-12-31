"""A dropped view resumes with a Range request, and a view over the cap stops instead of saving half of it.

No live requests: the session answers with fixed bodies, and one body raises mid-stream the way a real
connection does.
"""
import requests
import pytest

from gwt_fetch.net import Client, MAX_VIEW_BYTES, ViewTooLarge, stream_to
from gwt_fetch.store import BadDownload, Store


class Dropped(requests.Response):
    """A body that arrives in pieces and then drops, as a long download does."""

    def __init__(self, url, pieces, status=200):
        super().__init__()
        self.url = url
        self.status_code = status
        self.headers['Content-Type'] = 'image/jpeg'
        self._content = b''.join(pieces)
        self._content_consumed = True

    def iter_content(self, chunk_size=1, decode_unicode=False):
        for piece in [self._content[:len(self._content) // 2]]:
            yield piece
        raise requests.ConnectionError('connection reset by peer')


def answer(url, body, status=200, ctype='image/jpeg'):
    response = requests.Response()
    response.url = url
    response.status_code = status
    response.headers['Content-Type'] = ctype
    response._content = body
    response._content_consumed = True
    return response


def client_with(monkeypatch, answers, calls):
    def get(self, url, **kwargs):
        calls.append(kwargs.get('headers') or {})
        return answers.pop(0)

    monkeypatch.setattr(requests.Session, 'get', get)
    monkeypatch.setattr('gwt_fetch.net.time.sleep', lambda _seconds: None)
    return Client(delay=0, retries=2)


def test_a_dropped_stream_asks_for_the_rest_and_appends(tmp_path, monkeypatch):
    url = 'https://archive.example/tile.jpg'
    part = tmp_path / 'page.part'
    calls = []
    # the body is abcd and the connection drops after two of them: the rest is cd, then efgh of another page
    client = client_with(monkeypatch, [Dropped(url, [b'abcd']), answer(url, b'cdefgh', 206)], calls)
    response = stream_to(client, url, part)
    assert response.status_code == 206
    assert part.read_bytes() == b'abcdefgh'
    assert calls[0] == {}  # nothing to resume yet
    assert calls[1] == {'Range': 'bytes=2-'}  # the rest is asked for, not the whole view again


def test_a_server_that_ignores_the_range_starts_the_part_again(tmp_path, monkeypatch):
    url = 'https://archive.example/tile.jpg'
    part = tmp_path / 'page.part'
    part.write_bytes(b'abcd')
    calls = []
    client = client_with(monkeypatch, [answer(url, b'abcdefgh', 200)], calls)
    stream_to(client, url, part)
    assert calls[0] == {'Range': 'bytes=4-'}
    assert part.read_bytes() == b'abcdefgh'  # not b'abcdabcdefgh': the page is not saved twice over


def test_a_part_that_holds_the_whole_view_is_not_asked_for_again(tmp_path, monkeypatch):
    url = 'https://archive.example/tile.jpg'
    part = tmp_path / 'page.part'
    part.write_bytes(b'abcdefgh')
    calls = []
    client = client_with(monkeypatch, [answer(url, b'', 416)], calls)
    response = stream_to(client, url, part)
    assert response.status_code == 416
    assert part.read_bytes() == b'abcdefgh'
    assert len(calls) == 1


def test_a_view_over_the_cap_stops_and_keeps_the_part(tmp_path, monkeypatch):
    url = 'https://archive.example/tile.jpg'
    part = tmp_path / 'page.part'
    calls = []
    client = client_with(monkeypatch, [answer(url, b'abcdefghijkl')], calls)
    with pytest.raises(ViewTooLarge) as caught:
        stream_to(client, url, part, cap=4, chunk=2)
    assert caught.value.seen > caught.value.cap
    assert 'over the 4 bytes a view may take' in str(caught.value)
    assert part.exists() and part.stat().st_size == 4  # what arrived is kept, so the next run resumes it
    assert not list(tmp_path.glob('*.jpg'))  # nothing was published under the page's name


def test_a_web_page_is_not_written_as_a_view(tmp_path, monkeypatch):
    url = 'https://archive.example/tile.jpg'
    part = tmp_path / 'page.part'
    calls = []
    client = client_with(monkeypatch, [answer(url, b'<html>no</html>', 200, 'text/html')], calls)
    response = stream_to(client, url, part)
    assert response.status_code == 200
    assert not part.exists()


def test_the_cap_is_a_page_and_not_a_film():
    assert MAX_VIEW_BYTES == 64 << 20


def test_adopt_publishes_the_part_with_its_row_and_no_part_left(tmp_path):
    store = Store(tmp_path)
    part = store.part('0001_act', 'https://archive.example/a.jpg')
    part.write_bytes(b'\xff\xd8\xff\xe0jpeg bytes')
    final = store.adopt('0001_act', part, 'image/jpeg', 'act 1', 'https://archive.example/a.jpg', 'manifest')
    assert final.name == '0001_act.jpg'
    assert final.read_bytes() == b'\xff\xd8\xff\xe0jpeg bytes'
    assert not part.exists()
    store2 = Store(tmp_path)
    row = store2.rows['0001_act.jpg']
    assert row['label'] == 'act 1' and row['image_url'] == 'https://archive.example/a.jpg'


def test_adopt_never_overwrites_a_finished_file(tmp_path):
    store = Store(tmp_path)
    (tmp_path / '0001_act.jpg').write_bytes(b'\xff\xd8first')
    part = store.part('0001_act', 'https://archive.example/a.jpg')
    part.write_bytes(b'\xff\xd8second')
    final = store.adopt('0001_act', part, 'image/jpeg', 'act 1', 'https://archive.example/a.jpg', 'manifest')
    assert final.read_bytes() == b'\xff\xd8first'
    assert not part.exists()


def test_adopt_refuses_a_web_page_under_an_image_type(tmp_path):
    store = Store(tmp_path)
    part = store.part('0001_act', 'https://archive.example/a.jpg')
    part.write_bytes(b'<html>blocked</html>')
    with pytest.raises(BadDownload):
        store.adopt('0001_act', part, 'image/jpeg', 'act 1', 'https://archive.example/a.jpg', 'manifest')
    assert not (tmp_path / '0001_act.jpg').exists()


def test_adopt_with_no_content_type_takes_the_type_from_the_part(tmp_path):
    """A 416 answers with no Content-Type; the part it answers for is the whole view, so the extension
    comes from what is inside it."""
    store = Store(tmp_path)
    part = store.part('0001_act', 'https://archive.example/a.jpg')
    part.write_bytes(b'\xff\xd8\xff\xe0' + b'jpeg bytes')
    final = store.adopt('0001_act', part, None, 'act 1', 'https://archive.example/a.jpg', 'manifest')
    assert final.name == '0001_act.jpg' and final.exists()


def test_a_416_publishes_the_part_instead_of_failing_the_page(tmp_path, monkeypatch):
    """The reader asks for the rest, the server says the part is already the whole view, and the view is
    saved: a complete part is a saved page, not a failed one."""
    import types
    import requests
    from gwt_fetch import iiif

    canvas = types.SimpleNamespace(index=1, label='pag. 1', service='https://archive.example/iiif/2/aa',
                                   service_v3=False, image='', canvas_id='', permalink='', call_number='',
                                   refused='')
    store = Store(tmp_path)
    url = f'{canvas.service}/full/max/0/default.jpg'
    part = store.part('0001_pag-1', url)
    part.write_bytes(b'\xff\xd8\xff\xe0' + b'whole view')
    monkeypatch.setattr(iiif, 'stream_to', lambda client, u, p, **kw: answer(u, b'', 416))
    args = types.SimpleNamespace(native=False, format='auto')
    assert iiif._fetch_canvas(args, object(), store, canvas, 'manifest', None) is True
    assert (tmp_path / '0001_pag-1.jpg').read_bytes().endswith(b'whole view')


def test_the_part_of_one_url_is_not_the_part_of_another(tmp_path):
    store = Store(tmp_path)
    one = store.part('0001_act', 'https://archive.example/a.jpg')
    two = store.part('0001_act', 'https://other.example/a.jpg')
    assert one != two
    assert one.name.startswith('.0001_act.') and one.suffix == '.part'
