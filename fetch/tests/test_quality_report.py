"""quality --report: the pixels per line of a folder, and one row per folder to compare before opening any."""
import json

import pytest

from gwt_fetch import cli, quality

PIL = pytest.importorskip("PIL")
from PIL import Image, ImageDraw, ImageFilter  # noqa: E402


def _page(folder, name="0001_view.png", *, pitch=34, ink=0, paper=255, blur=0.0, size=(400, 560), lines=12):
    """An invented page of text: bars on a paper at a known distance, optionally soft."""
    folder.mkdir(parents=True, exist_ok=True)
    im = Image.new("L", size, paper)
    d = ImageDraw.Draw(im)
    for i in range(lines):
        y = 20 + i * pitch
        d.rectangle([20, y, size[0] - 20, y + max(2, pitch // 3)], fill=ink)
    if blur:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    path = folder / name
    im.save(path)
    return path


def _args(folder, **kw):
    base = {"folder": folder, "blur_threshold": quality.BLUR_THRESHOLD,
            "contrast_threshold": quality.CONTRAST_THRESHOLD, "out": None, "json": False, "report": False}
    base.update(kw)
    return type("A", (), base)()


def test_pixels_per_line_is_the_distance_between_two_lines(tmp_path):
    path = _page(tmp_path / "reg", pitch=34)
    assert abs(quality.px_per_line(path) - 34) <= 1


def test_a_page_bigger_than_the_measure_reports_its_own_pixels(tmp_path):
    # la medida se toma en una copia de 900 px como mucho: el numero que se publica es el del fichero guardado
    path = _page(tmp_path / "big", pitch=60, size=(1200, 1800), lines=20)
    assert abs(quality.px_per_line(path) - 60) <= 2


def test_a_blank_page_has_no_pixels_per_line(tmp_path):
    folder = tmp_path / "blank"
    folder.mkdir()
    Image.new("L", (400, 560), 255).save(folder / "0001_view.png")
    assert quality.px_per_line(folder / "0001_view.png") == 0.0
    assert quality.rows(folder)[0]["px_per_line"] == ""  # una pagina en blanco no tiene renglon que medir


def test_a_view_that_is_not_an_image_has_no_pixels_per_line(tmp_path):
    folder = tmp_path / "refused"
    folder.mkdir()
    (folder / "0001_view.jpg").write_bytes(b"<html>403 Forbidden</html>")
    assert quality.px_per_line(folder / "0001_view.jpg") == 0.0
    assert quality.folder_row(folder)["px_per_line"] == ""


def test_three_folders_get_one_row_each(tmp_path, capsys):
    sharp, soft, refused = tmp_path / "reg-1835", tmp_path / "reg-1840", tmp_path / "reg-1844"
    _page(sharp, pitch=34)
    _page(sharp, name="0002_view.png", pitch=34)
    _page(soft, pitch=20)
    _page(soft, name="0002_view.png", pitch=20, blur=6.0)
    refused.mkdir()
    (refused / "0001_view.jpg").write_bytes(b"<html>403 Forbidden</html>")
    assert quality.run(_args([str(sharp), str(soft), str(refused)], report=True), None) == 0
    said = capsys.readouterr()
    lines = said.out.splitlines()
    assert lines[0].split("\t") == quality.REPORT_COLUMNS
    rows = [dict(zip(quality.REPORT_COLUMNS, line.split("\t"))) for line in lines[1:]]
    assert [row["folder"] for row in rows] == ["reg-1835", "reg-1840", "reg-1844"]
    assert rows[0]["views"] == "2" and rows[0]["px_per_line"] == "34.0" and rows[0]["soft"] == "0"
    assert rows[1]["soft"] == "1"  # la carpeta blanda se ve en una linea, sin abrir la vista
    assert rows[2]["views"] == "1" and rows[2]["unreadable"] == "1" and rows[2]["px_per_line"] == ""
    assert "3 folders" in said.err and "20.0 px per line, in reg-1840" in said.err


def test_the_report_answers_as_json_too(tmp_path, capsys):
    _page(tmp_path / "reg", pitch=34)
    assert quality.run(_args([str(tmp_path / "reg")], report=True, json=True), None) == 0
    data = json.loads(capsys.readouterr().out)
    assert data[0]["folder"] == "reg" and data[0]["px_per_line"] == "34.0"


def test_the_report_writes_the_same_table_to_a_file(tmp_path, capsys):
    _page(tmp_path / "reg", pitch=34)
    out = tmp_path / "folders.tsv"
    assert quality.run(_args([str(tmp_path / "reg")], report=True, out=str(out)), None) == 0
    capsys.readouterr()
    assert out.read_text().splitlines()[0].split("\t") == quality.REPORT_COLUMNS


def test_several_folders_without_report_are_refused(tmp_path, capsys):
    _page(tmp_path / "one", pitch=34)
    _page(tmp_path / "two", pitch=34)
    assert quality.run(_args([str(tmp_path / "one"), str(tmp_path / "two")]), None) == 2
    assert "--report" in capsys.readouterr().err


def test_a_folder_that_is_not_a_folder_is_refused_in_report_mode(tmp_path, capsys):
    assert quality.run(_args([str(tmp_path / "nope")], report=True), None) == 2
    assert "not a folder" in capsys.readouterr().err


def test_report_reads_no_network(tmp_path, monkeypatch):
    from gwt_fetch import net

    def boom(*a, **kw):
        raise AssertionError("quality must not build a client")

    monkeypatch.setattr(net, "Client", boom)
    _page(tmp_path / "reg", pitch=34)
    assert cli.main(["quality", "--folder", str(tmp_path / "reg"), "--report"]) == 0


def _recorded_profiles():
    """Los perfiles de tinta grabados de tres actas reales, sin ningun dato que las identifique."""
    from pathlib import Path
    data = Path(__file__).parent / "data" / "row-ink-profiles.txt"
    for line in data.read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        name, rows, profile = line.split(" ", 2)
        yield name, int(rows), [int(value) for value in profile.split(",")]


def test_a_profile_recorded_from_a_real_act_gives_its_lines():
    # tres actas reales daban cero porque una fila oscura ponia el suelo por encima de los renglones: con el
    # extremo alto del suelo en el percentil 90 las tres miden, y el paso cae donde lo tiene un acta a 900 px
    for name, rows, profile in _recorded_profiles():
        pitch = quality._pitch_of_profile(profile, rows)
        assert 15 <= pitch <= 60, f"{name} dio {pitch}"


def test_the_recorded_pages_measured_nothing_with_the_darkest_row_as_the_top():
    # el mismo perfil con el suelo de antes: cero, que es lo que habia que arreglar
    for name, rows, profile in _recorded_profiles():
        floor_share, quality.LINE_PEAK_SHARE = quality.LINE_PEAK_SHARE, 1.0
        try:
            assert quality._pitch_of_profile(profile, rows) == 0.0, name
        finally:
            quality.LINE_PEAK_SHARE = floor_share


def test_one_dark_row_does_not_lift_the_floor_over_the_lines(tmp_path):
    # una raya negra (un arañazo, el lomo) en una pagina de tinta floja: la fila mas oscura no puede poner el suelo
    folder = tmp_path / "scratch"
    folder.mkdir()
    im = Image.new("L", (400, 560), 165)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 300, 399, 300], fill=0)
    for i in range(12):
        y = 20 + i * 34
        d.rectangle([20, y, 380, y + 2], fill=140)
    path = folder / "0001_view.png"
    im.save(path)
    assert abs(quality.px_per_line(path) - 34) <= 1


def test_two_lines_are_not_a_pitch_to_measure(tmp_path):
    # un recorte de dos renglones no da una mediana: es un dato que no se puede sostener
    folder = tmp_path / "two"
    folder.mkdir()
    im = Image.new("L", (400, 200), 255)
    d = ImageDraw.Draw(im)
    for y in (20, 54):
        d.rectangle([20, y, 380, y + 11], fill=0)
    path = folder / "0001_view.png"
    im.save(path)
    assert quality.px_per_line(path) == 0.0


def test_a_page_photographed_on_a_table_does_not_invent_a_pitch(tmp_path):
    # la geometria exacta que dio 695 px por linea: papel gris con textura, 17 renglones a 43 y un margen negro
    # de 60 px en los cuatro bordes. Dos bandas separadas casi la pagina entera no son dos renglones
    folder = tmp_path / "table"
    folder.mkdir()
    im = Image.new("L", (900, 756), 170)
    d = ImageDraw.Draw(im)
    for x in range(0, 900, 2):
        d.line([x, 0, x, 755], fill=105)
    for i in range(17):
        y = int(10 + i * 736 / 17)
        d.rectangle([100, y, 800, y + 11], fill=70)
    for box in ([0, 0, 900, 60], [0, 696, 900, 756], [0, 0, 60, 756], [840, 0, 900, 756]):
        d.rectangle(box, fill=0)
    path = folder / "0001_view.png"
    im.save(path)
    assert quality.px_per_line(path) == 0.0


def test_three_bands_a_page_apart_are_not_a_line_pitch(tmp_path):
    # tres bandas: una arriba, un renglon en medio y otra abajo. Ya no las para el minimo de bandas, las para el
    # techo: la mediana entre sus centros es media pagina, no un paso de linea
    folder = tmp_path / "three"
    folder.mkdir()
    im = Image.new("L", (400, 756), 255)
    d = ImageDraw.Draw(im)
    d.rectangle([20, 10, 380, 41], fill=0)
    d.rectangle([20, 370, 380, 381], fill=0)
    d.rectangle([20, 700, 380, 731], fill=0)
    path = folder / "0001_view.png"
    im.save(path)
    assert quality.px_per_line(path) == 0.0


def test_a_dark_band_away_from_the_lines_is_not_a_line_pitch(tmp_path):
    # una banda oscura (la mesa, el lomo) y dos renglones muy abajo: la distancia entre la banda y el texto no es
    # el paso de linea, y darla seria peor que no dar nada
    folder = tmp_path / "band"
    folder.mkdir()
    im = Image.new("L", (400, 560), 165)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 5, 399, 20], fill=25)
    for y in (400, 443):
        d.rectangle([20, y, 380, y + 11], fill=60)
    path = folder / "0001_view.png"
    im.save(path)
    assert quality.px_per_line(path) == 0.0


def test_a_dark_margin_and_textured_paper_still_give_the_lines(tmp_path):
    # la foto de una pagina sobre una mesa oscura, con el papel texturado: el paso es el de los renglones, no la pagina
    folder = tmp_path / "table"
    folder.mkdir()
    im = Image.new("L", (400, 560), 25)
    d = ImageDraw.Draw(im)
    d.rectangle([60, 60, 339, 499], fill=165)
    for x in range(60, 340, 2):
        d.line([x, 60, x, 499], fill=100)
    for i in range(12):
        y = 70 + i * 34
        d.rectangle([70, y, 330, y + 11], fill=60)
    path = folder / "0001_view.png"
    im.save(path)
    assert abs(quality.px_per_line(path) - 34) <= 1


def test_a_page_of_grey_paper_with_texture_measures_its_lines(tmp_path):
    # una foto de un registro: papel gris con textura y tinta que no llega a negro; cada fila lleva algo de tinta,
    # asi que el suelo no puede ser una parte de la fila mas oscura, que dejaria toda la pagina en una sola banda
    folder = tmp_path / "grey"
    folder.mkdir()
    im = Image.new("L", (400, 560), 165)
    d = ImageDraw.Draw(im)
    for x in range(0, 400, 2):
        d.line([x, 0, x, 559], fill=100)  # la textura del papel, una raya si y otra no
    for i in range(12):
        y = 20 + i * 34
        d.rectangle([20, y, 380, y + 11], fill=60)
    path = folder / "0001_view.png"
    im.save(path)
    assert abs(quality.px_per_line(path) - 34) <= 1


def test_lines_that_fill_the_width_are_still_two_lines(tmp_path):
    # renglones que ocupan casi todo el ancho: cuando la fila es casi toda tinta, el papel lo da la pagina
    folder = tmp_path / "wide"
    folder.mkdir()
    im = Image.new("L", (400, 560), 255)
    d = ImageDraw.Draw(im)
    for i in range(12):
        y = 20 + i * 34
        d.rectangle([4, y, 395, y + 11], fill=0)
    path = folder / "0001_view.png"
    im.save(path)
    assert abs(quality.px_per_line(path) - 34) <= 1


def test_a_page_photographed_on_a_dark_background_still_measures_its_lines(tmp_path):
    # el papel es negro y la tinta clara: la pagina se mide igual, porque la tinta es lo que sobresale del papel
    folder = tmp_path / "dark"
    folder.mkdir()
    im = Image.new("L", (400, 560), 20)
    d = ImageDraw.Draw(im)
    for i in range(12):
        y = 20 + i * 34
        d.rectangle([20, y, 380, y + 11], fill=235)
    path = folder / "0001_view.png"
    im.save(path)
    assert abs(quality.px_per_line(path) - 34) <= 1


def test_vertical_rules_do_not_hide_the_lines(tmp_path):
    # un registro con dos rayas verticales: la raya suma lo mismo a todas las filas y aun asi se ven los renglones
    folder = tmp_path / "ruled"
    folder.mkdir()
    im = Image.new("L", (400, 560), 255)
    d = ImageDraw.Draw(im)
    for x in (60, 340):
        d.rectangle([x, 0, x + 1, 560], fill=0)
    for i in range(12):
        y = 20 + i * 34
        d.rectangle([70, y, 330, y + 11], fill=0)
    path = folder / "0001_view.png"
    im.save(path)
    assert abs(quality.px_per_line(path) - 34) <= 1
