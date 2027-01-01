"""One pace per host, on disk, shared between readers. Offline and with a clock of our own."""
import json

import pytest

from gwt_fetch import pace
from gwt_fetch.net import Client


class Clock:
    def __init__(self):
        self.now = 1000.0
        self.slept = []

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


def test_two_readers_share_the_gap_of_one_host(tmp_path, monkeypatch):
    monkeypatch.setenv('GWT_PACE_DIR', str(tmp_path / 'ritmo'))
    clock = Clock()
    assert pace.wait_for('archivo.invalid', 3.0, clock=clock.time, sleep=clock.sleep) == 0.0
    # a second reader, a second process as far as the archive is concerned, still waits
    waited = pace.wait_for('archivo.invalid', 3.0, clock=clock.time, sleep=clock.sleep)
    assert waited == pytest.approx(3.0), waited
    assert clock.slept == [pytest.approx(3.0)]


def test_another_host_has_its_own_gap(tmp_path, monkeypatch):
    monkeypatch.setenv('GWT_PACE_DIR', str(tmp_path / 'ritmo'))
    clock = Clock()
    pace.wait_for('uno.invalid', 3.0, clock=clock.time, sleep=clock.sleep)
    assert pace.wait_for('otro.invalid', 3.0, clock=clock.time, sleep=clock.sleep) == 0.0


def test_the_gap_is_a_file_per_host_with_the_last_request(tmp_path, monkeypatch):
    monkeypatch.setenv('GWT_PACE_DIR', str(tmp_path / 'ritmo'))
    clock = Clock()
    pace.wait_for('archivo.invalid', 3.0, clock=clock.time, sleep=clock.sleep)
    saved = json.loads((tmp_path / 'ritmo' / 'archivo.invalid.json').read_text())
    assert saved['gap'] == 3.0 and saved['last'] == clock.now
    assert pace.last_request('archivo.invalid') > 0


def test_a_gap_of_zero_waits_nothing_and_records_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv('GWT_PACE_DIR', str(tmp_path / 'ritmo'))
    clock = Clock()
    assert pace.wait_for('archivo.invalid', 0.0, clock=clock.time, sleep=clock.sleep) == 0.0
    assert not (tmp_path / 'ritmo').exists()
    assert clock.slept == []


def test_a_read_only_pace_folder_never_breaks_a_fetch(tmp_path, monkeypatch):
    monkeypatch.setenv('GWT_PACE_DIR', str(tmp_path / 'no' / 'se' / 'puede'))
    (tmp_path / 'no').write_text('un fichero donde iba la carpeta')
    clock = Clock()
    assert pace.wait_for('archivo.invalid', 3.0, clock=clock.time, sleep=clock.sleep) == 0.0


def test_the_client_uses_the_shared_pace(tmp_path, monkeypatch):
    """A client with a delay records the host, so the next client does not start from zero."""
    monkeypatch.setenv('GWT_PACE_DIR', str(tmp_path / 'ritmo'))
    clock = Clock()
    monkeypatch.setattr(pace.time, 'time', clock.time)
    monkeypatch.setattr(pace.time, 'sleep', clock.sleep)
    client = Client(delay=3.0)
    client._wait('https://archivo.invalid/iiif/1/manifest')
    assert (tmp_path / 'ritmo' / 'archivo.invalid.json').exists()


def test_the_file_is_named_by_a_slug_of_the_host(tmp_path, monkeypatch):
    """A host with a port or an odd character still gets one safe name, and two spellings of one host one file."""
    monkeypatch.setenv('GWT_PACE_DIR', str(tmp_path / 'ritmo'))
    assert pace.pace_file('archivo.invalid').name == 'archivo.invalid.json'
    assert pace.pace_file('Archivo.Invalid:8080').name == 'archivo.invalid_8080.json'
    assert pace.pace_file('  ').name == 'host.json'
