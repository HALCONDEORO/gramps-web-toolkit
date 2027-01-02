"""calibrate: the floor a book needs is recorded once, and `doubt --book` judges by it.

Every name, book and crop here is invented: the store is a temporary file and the samples are bars of ink.
"""
import json

import pytest

from gwt_fetch import calibrate, cli, doubt

PIL = pytest.importorskip("PIL")
from PIL import Image, ImageDraw  # noqa: E402


def _sample(tmp_path, name="muestra.png", *, lines=14, pitch=34):
    """An invented crop of lines: the line pitch it measures is what a calibration records."""
    im = Image.new("L", (400, 40 + lines * pitch), 255)
    d = ImageDraw.Draw(im)
    for i in range(lines):
        y = 20 + i * pitch
        d.rectangle([40, y, 360, y + 10], fill=20)
    path = tmp_path / name
    im.save(path)
    return path


def test_a_sample_sets_the_floor_to_its_line_pitch(tmp_path):
    sample = _sample(tmp_path)
    measured = doubt.measure(sample)["px_per_line"]
    data, row = calibrate.record(tmp_path / "c.json", "FRAD041_4_E_007_002", sample=str(sample),
                                 script="procesal")
    assert row["floor"] == round(measured, 1)
    assert row["source"] == "sample"
    assert row["script"] == "procesal"
    assert row["sample"] == str(sample)
    assert row["measured"]["px_per_line"] == measured
    assert data["books"]["FRAD041_4_E_007_002"] == row


def test_a_sample_without_a_line_pitch_is_refused(tmp_path):
    """Un recorte de una linea no calibra un libro: sin interlineado no hay numero que guardar."""
    with pytest.raises(SystemExit) as exc:
        calibrate.record(tmp_path / "c.json", "B-1", sample=str(_sample(tmp_path, "una.png", lines=1)))
    assert "no line pitch" in str(exc.value)
    assert not (tmp_path / "c.json").exists()


def test_the_floor_typed_is_kept_as_typed(tmp_path):
    data, row = calibrate.record(tmp_path / "c.json", "B-2", floor=24.04, script="printed")
    assert row["floor"] == 24.0
    assert row["source"] == "flag"
    assert "measured" not in row
    assert "sample" not in row


@pytest.mark.parametrize("how", [{"floor": 0}, {"floor": -3}])
def test_a_floor_that_is_not_a_pitch_is_refused(tmp_path, how):
    with pytest.raises(SystemExit) as exc:
        calibrate.record(tmp_path / "c.json", "B-3", **how)
    assert "more than zero" in str(exc.value)


def test_asking_for_two_floors_at_once_is_refused(tmp_path):
    with pytest.raises(SystemExit) as exc:
        calibrate.record(tmp_path / "c.json", "B-4", floor=20, sample=str(_sample(tmp_path)))
    assert "one of --floor PX or --from IMG" in str(exc.value)


def test_a_book_without_a_name_is_refused(tmp_path):
    with pytest.raises(SystemExit) as exc:
        calibrate.record(tmp_path / "c.json", "  ", floor=20)
    assert "--book" in str(exc.value)


def test_recording_again_replaces_the_floor_and_keeps_the_first_day(tmp_path):
    store = tmp_path / "c.json"
    calibrate.save(store, calibrate.record(store, "B-5", floor=18, today="2026-12-01")[0])
    data, row = calibrate.record(store, "B-5", floor=26, today="2027-01-02")
    assert row["floor"] == 26
    assert row["first_seen"] == "2026-12-01"
    assert row["recorded"] == "2027-01-02"
    assert len(data["books"]) == 1


def test_the_store_round_trips_and_the_listing_names_the_books(tmp_path):
    store = tmp_path / "c.json"
    calibrate.save(store, calibrate.record(store, "B-6", floor=19)[0])
    calibrate.save(store, calibrate.record(store, "B-7", floor=25, script="procesal")[0])
    loaded = calibrate.load(store)
    assert set(loaded["books"]) == {"B-6", "B-7"}
    assert loaded["version"] == calibrate.VERSION
    rows = calibrate.table(loaded)
    assert {r[0] for r in rows} == {"B-6", "B-7"}
    assert all(len(r) == 6 for r in rows)


def test_a_file_that_is_not_a_store_is_refused(tmp_path):
    bad = tmp_path / "c.json"
    bad.write_text(json.dumps({"libros": []}), encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        calibrate.load(bad)
    assert "not a calibration store" in str(exc.value)


def test_doubt_reads_the_floor_of_the_book(tmp_path):
    """El suelo del libro manda sobre el del guion, y el veredicto dice de donde salio."""
    store = tmp_path / "c.json"
    crop = _sample(tmp_path, "recorte.png", lines=8)
    calibrate.save(store, calibrate.record(store, "B-8", floor=60, script="procesal")[0])
    answer = doubt.judge(crop, book="B-8", calibration=str(store))
    assert answer["floor"] == 60
    assert answer["floor_source"] == "book"
    assert answer["book"] == "B-8"
    assert answer["script"] == "procesal"
    assert answer["state"] in (doubt.DOUBTFUL, doubt.ILLEGIBLE)


def test_a_floor_typed_for_this_crop_beats_the_book(tmp_path):
    store = tmp_path / "c.json"
    crop = _sample(tmp_path, "recorte.png", lines=8)
    calibrate.save(store, calibrate.record(store, "B-9", floor=60)[0])
    answer = doubt.judge(crop, floor=5, book="B-9", calibration=str(store))
    assert answer["floor"] == 5
    assert answer["floor_source"] == "flag"


def test_a_book_that_was_never_calibrated_says_how(tmp_path):
    with pytest.raises(SystemExit) as exc:
        doubt.judge(_sample(tmp_path, "recorte.png", lines=8), book="B-10", calibration=str(tmp_path / "c.json"))
    assert "calibrate --book B-10" in str(exc.value)


def test_without_a_book_the_script_floor_still_answers(tmp_path):
    answer = doubt.judge(_sample(tmp_path, "recorte.png", lines=8))
    assert answer["floor"] == doubt.SCRIPT_FLOORS["humanistic"]
    assert answer["floor_source"] == "script"
    assert answer["book"] is None


def test_the_command_records_and_the_command_lists(tmp_path, capsys):
    store = tmp_path / "c.json"
    sample = _sample(tmp_path)
    assert calibrate.main(["--book", "B-11", "--from", str(sample), "--store", str(store)]) == 0
    assert "floor" in capsys.readouterr().out
    assert calibrate.main(["--book", "B-11", "--list", "--store", str(store), "--json"]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["count"] == 1
    assert printed["books"]["B-11"]["source"] == "sample"


def test_the_parser_knows_the_command():
    assert "calibrate" in cli.parser()._subparsers._group_actions[0].choices


def test_the_command_line_reaches_the_book_end_to_end(tmp_path, capsys):
    """El despacho de `gwt-fetch doubt` reenvia --book y --calibration: sin eso el libro se ignora en silencio y
    el suelo vuelve al del guion, que es justo lo que el registro existe para evitar."""
    store = tmp_path / "c.json"
    crop = _sample(tmp_path, "recorte.png", lines=8)
    calibrate.save(store, calibrate.record(store, "B-12", floor=40, script="procesal")[0])
    code = cli.main(["doubt", str(crop), "--book", "B-12", "--calibration", str(store), "--json"])
    answer = json.loads(capsys.readouterr().out)
    assert code in (1, 3)
    assert answer["floor"] == 40
    assert answer["floor_source"] == "book"
    assert answer["book"] == "B-12"
    assert answer["script"] == "procesal"


def test_the_command_line_without_a_book_still_judges_by_the_script(tmp_path, capsys):
    crop = _sample(tmp_path, "recorte.png", lines=8)
    code = cli.main(["doubt", str(crop), "--json"])
    answer = json.loads(capsys.readouterr().out)
    assert code == 0
    assert answer["floor"] == doubt.SCRIPT_FLOORS["humanistic"]
    assert answer["floor_source"] == "script"
    assert answer["book"] is None


def test_a_script_that_contradicts_the_book_is_refused(tmp_path):
    """El suelo se midio en la mano del libro: juzgarlo con otra mezcla dos reglas, y se dice en vez de mezclarlas."""
    store = tmp_path / "c.json"
    crop = _sample(tmp_path, "recorte.png", lines=8)
    calibrate.save(store, calibrate.record(store, "B-13", floor=40, script="procesal")[0])
    with pytest.raises(SystemExit) as exc:
        doubt.judge(crop, book="B-13", script="printed", calibration=str(store))
    assert "contradicts the hand recorded" in str(exc.value)


def test_a_sample_without_pillow_is_a_message_not_a_traceback(tmp_path, monkeypatch):
    sample = _sample(tmp_path)
    monkeypatch.setattr(doubt, "_has_pillow", lambda: False)
    with pytest.raises(SystemExit) as exc:
        calibrate.record(tmp_path / "c.json", "B-14", sample=str(sample))
    assert "needs Pillow" in str(exc.value)
