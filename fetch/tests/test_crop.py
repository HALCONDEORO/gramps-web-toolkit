"""gwt-fetch crop: pieces beside the original, sizes, and a manifest.tsv row naming the source. Offline."""
import argparse
import hashlib
import sys

import pytest

from gwt_fetch import cli, crop
from gwt_fetch.store import Store
from test_fetch import rows

Image = pytest.importorskip("PIL.Image")


def args(images, **kw):
    base = dict(images=[str(i) for i in images], box=None, grid=None, half=None, from_size=None,
                overlap="0%", max=None, out=None)
    base.update(kw)
    return argparse.Namespace(**base)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def page(tmp_path):
    """A 4000x3000 page saved by a download, with its manifest.tsv row."""
    p = tmp_path / "0001_pag-1.png"
    Image.new("RGB", (4000, 3000), "white").save(p)
    Store(tmp_path).record(p, "pag. 1", "https://img.example/iiif/2/A/full/max/0/default.jpg",
                           "https://img.example/manifest")
    return p


def size(path):
    with Image.open(path) as im:
        return im.size


def test_box_writes_a_piece_and_a_row_naming_the_source(page):
    assert crop.run(args([page], box="100,200,1500,800")) == 0
    out = page.parent / "0001_pag-1_box-100-200-1500-800.jpg"
    assert size(out) == (1500, 800 + crop.CITE_BAND)  # la banda de la cita va debajo, nunca sobre la tinta
    row = {r["file"]: r for r in rows(page.parent / "manifest.tsv")}[out.name]
    assert row["sha256"] == sha(out)
    assert row["label"] == f"crop 100,200,1500,800 of 0001_pag-1.png sha256:{sha(page)}"
    assert row["image_url"] == "https://img.example/iiif/2/A/full/max/0/default.jpg#xywh=100,200,1500,800"
    assert row["manifest_url"] == "https://img.example/manifest"


def test_box_from_a_preview_scales_to_the_page(page):
    # measured on a 1000x750 preview: a quarter of the real size
    assert crop.run(args([page], box="25,50,500,250", from_size="1000x750")) == 0
    assert size(page.parent / "0001_pag-1_box-100-200-2000-1000.jpg") == (2000, 1000 + crop.CITE_BAND)


def test_box_past_the_edge_is_refused(page):
    with pytest.raises(SystemExit, match="reaches past"):
        crop.run(args([page], box="3000,0,1001,10"))
    assert not list(page.parent.glob("*_box-*"))


def test_grid_tiles_cover_the_page(page):
    assert crop.run(args([page], grid="2x3")) == 0
    tiles = sorted(page.parent.glob("0001_pag-1_grid2x3-*.jpg"))
    assert len(tiles) == 6
    assert {size(t) for t in tiles} == {(2000, 1000 + crop.CITE_BAND)}
    shas = {r["file"]: r["sha256"] for r in rows(page.parent / "manifest.tsv")}
    assert all(shas[t.name] == sha(t) for t in tiles)


def test_grid_overlap_reaches_into_neighbours(page):
    assert crop.run(args([page], grid="2x3", overlap="10%")) == 0
    d = page.parent
    assert size(d / "0001_pag-1_grid2x3-r1c1.jpg") == (2200, 1100 + crop.CITE_BAND)   # corner: grows on two sides
    assert size(d / "0001_pag-1_grid2x3-r2c2.jpg") == (2200, 1200 + crop.CITE_BAND)   # middle row: grows up and down
    url = {r["file"]: r["image_url"] for r in rows(d / "manifest.tsv")}["0001_pag-1_grid2x3-r2c2.jpg"]
    assert url.endswith("#xywh=1800,900,2200,1200")


def test_half_with_max(page):
    assert crop.run(args([page], half="right", max=1600)) == 0
    out = page.parent / "0001_pag-1_right.jpg"
    assert size(out) == (1067, 1600 + crop.CITE_BAND)  # longest side 3000 -> 1600
    row = {r["file"]: r for r in rows(page.parent / "manifest.tsv")}[out.name]
    assert row["image_url"].endswith("#xywh=2000,0,2000,3000")  # the box stays in source pixels


def test_rerun_never_overwrites(page):
    crop.run(args([page], half="left"))
    out = page.parent / "0001_pag-1_left.jpg"
    before = out.stat().st_mtime_ns
    crop.run(args([page], half="left"))
    assert out.stat().st_mtime_ns == before
    assert [r["file"] for r in rows(page.parent / "manifest.tsv")].count(out.name) == 1


def test_a_piece_on_disk_without_a_row_gets_its_row_back(page, capsys):
    crop.run(args([page], half="left"))
    m = page.parent / "manifest.tsv"
    m.write_text("".join(ln for ln in m.read_text().splitlines(keepends=True) if "_left.jpg" not in ln))
    capsys.readouterr()
    assert crop.run(args([page], half="left")) == 0
    assert capsys.readouterr().out == ""  # nothing cut again
    assert [r["file"] for r in rows(m)].count("0001_pag-1_left.jpg") == 1


def test_image_without_a_row_uses_its_file_name(tmp_path):
    p = tmp_path / "scan.jpg"
    Image.new("L", (300, 200)).save(p)
    assert crop.run(args([p], half="left")) == 0
    row = rows(tmp_path / "manifest.tsv")[0]
    assert row["image_url"] == "scan.jpg#xywh=0,0,150,200" and row["manifest_url"] == ""


def test_without_pillow_exits_2(page, monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "PIL", None)
    assert crop.run(args([page], half="left")) == 2
    assert "needs Pillow" in capsys.readouterr().err


def test_cli_wires_crop(page):
    assert cli.main(["crop", str(page), "--grid", "1x2"]) == 0
    assert len(list(page.parent.glob("0001_pag-1_grid1x2-*.jpg"))) == 2
    with pytest.raises(SystemExit):
        cli.parser().parse_args(["crop", str(page)])  # one of --box, --grid, --half is required


def test_box_to_the_preview_edge_stays_inside_the_page(tmp_path):
    # 150+750 ends at the preview's right edge; scaling x and w apart rounded to 822+4108 = 4930 > 4929
    p = tmp_path / "wide.png"
    Image.new("L", (4929, 600)).save(p)
    assert crop.run(args([p], box="150,0,750,110", from_size="900x110")) == 0
    out = tmp_path / "wide_box-822-0-4107-600.jpg"
    assert size(out) == (4107, 600 + crop.CITE_BAND)


@pytest.mark.parametrize("header", ["archivo\tURL\tqué es", "file\turl\twhat"])
def test_a_foreign_manifest_is_never_written_to(tmp_path, header):
    """A manifest.tsv another tool wrote: crop refuses it, and --out puts the pieces somewhere clean."""
    p = tmp_path / "scan.png"
    Image.new("L", (300, 200)).save(p)
    theirs = tmp_path / "manifest.tsv"
    theirs.write_text(header + "\nscan.png\thttps://a.example/1\tpage\n", encoding="utf-8")
    before = theirs.read_bytes()
    with pytest.raises(SystemExit, match="--out"):
        crop.run(args([p], half="left"))
    assert theirs.read_bytes() == before and not list(tmp_path.glob("scan_*"))
    out = tmp_path / "pieces"
    assert crop.run(args([p], half="left", out=str(out))) == 0
    assert theirs.read_bytes() == before
    row = rows(out / "manifest.tsv")[0]
    assert row["file"] == "scan_left.jpg" and row["image_url"] == "../scan.png#xywh=0,0,150,200"


def test_out_keeps_the_source_row(page, tmp_path):
    out = tmp_path / "pieces"
    assert cli.main(["crop", str(page), "--half", "left", "--out", str(out)]) == 0
    row = rows(out / "manifest.tsv")[0]
    assert row["image_url"] == "https://img.example/iiif/2/A/full/max/0/default.jpg#xywh=0,0,2000,3000"
    assert row["manifest_url"] == "https://img.example/manifest"


def test_a_crop_of_a_crop_points_into_the_original(page):
    """One #xywh= fragment, in the original's pixels, even when the parent piece was shrunk."""
    assert crop.run(args([page], half="right", max=1600)) == 0
    piece = page.parent / "0001_pag-1_right.jpg"   # 1067x1600, from 2000,0,2000,3000
    assert crop.run(args([piece], half="left")) == 0
    url = {r["file"]: r["image_url"] for r in rows(page.parent / "manifest.tsv")}["0001_pag-1_right_left.jpg"]
    assert url == "https://img.example/iiif/2/A/full/max/0/default.jpg#xywh=2000,0,999,3000"


def test_flags_that_do_not_apply_are_refused(page):
    with pytest.raises(SystemExit, match="--overlap"):
        crop.run(args([page], box="0,0,10,10", overlap="10%"))
    with pytest.raises(SystemExit, match="--from-size"):
        crop.run(args([page], half="left", from_size="900x600"))
    assert not list(page.parent.glob("0001_pag-1_*"))


@pytest.mark.parametrize("flags, message", [
    (dict(box="1,2,3"), "x,y,w,h"),
    (dict(box="a,b,c,d"), "x,y,w,h"),
    (dict(box="0,0,0,5"), "above 0"),
    (dict(grid="0x3"), "AxB"),
    (dict(grid="2x3", overlap="50%"), "under 50"),
])
def test_bad_flag_values_stop_with_a_message(page, flags, message):
    with pytest.raises(SystemExit, match=message):
        crop.run(args([page], **flags))
    assert not list(page.parent.glob("0001_pag-1_*"))


def test_a_missing_image_stops_with_a_message(tmp_path):
    with pytest.raises(SystemExit, match="no such file"):
        crop.run(args([tmp_path / "nope.jpg"], half="left"))


def test_a_page_with_transparency_is_saved_as_jpeg(tmp_path):
    """Las dos vias: con la banda de la cita, y lisa con --no-cite, que guarda la pieza tal cual sale del recorte."""
    p = tmp_path / "scan.png"
    Image.new("RGBA", (400, 300), (255, 255, 255, 0)).save(p)
    assert crop.run(args([p], half="left")) == 0
    assert size(tmp_path / "scan_left.jpg") == (200, 300 + crop.CITE_BAND)
    other = tmp_path / "lisa"
    assert crop.run(args([p], half="right", no_cite=True, out=str(other))) == 0
    assert size(other / "scan_right.jpg") == (200, 300), 'la via lisa tambien tiene que convertir antes de guardar' 


def test_frac_cuts_a_box_given_as_fractions_of_the_page(page):
    assert crop.run(args([page], frac="0.25,0.5,0.5,0.25")) == 0
    piece = page.parent / "0001_pag-1_frac-250-500-500-250.jpg"
    assert size(piece) == (2000, 750 + crop.CITE_BAND)
    row = {r["file"]: r for r in rows(page.parent / "manifest.tsv")}[piece.name]
    assert row["image_url"].endswith("#xywh=1000,1500,2000,750")


def test_frac_of_half_measures_on_that_half_and_lands_in_source_pixels(page):
    assert crop.run(args([page], frac="0,0,0.5,0.5", of_half="right")) == 0
    piece = page.parent / "0001_pag-1_right-frac-000-000-500-500.jpg"
    assert size(piece) == (1000, 1500 + crop.CITE_BAND)
    row = {r["file"]: r for r in rows(page.parent / "manifest.tsv")}[piece.name]
    assert row["image_url"].endswith("#xywh=2000,0,1000,1500")


@pytest.mark.parametrize("bad", ["0.5,0.5,0.6,0.1", "1,0,0.5,0.5", "a,b,c,d", "0.1,0.1,0.1", "0,0,0,0.5"])
def test_frac_outside_the_image_or_malformed_is_refused(page, bad):
    with pytest.raises(SystemExit):
        crop.run(args([page], frac=bad))


def test_of_half_without_frac_is_refused(page):
    with pytest.raises(SystemExit):
        crop.run(args([page], box="0,0,10,10", of_half="left"))


def test_cli_wires_frac(page):
    assert cli.main(["crop", str(page), "--frac", "0,0,0.5,0.5", "--of-half", "left"]) == 0


def _inked(size=(120, 160), edge=None):
    """Una pagina con tinta hasta el borde pedido: el caso de un recorte que se come el encuadernado."""
    from PIL import Image, ImageDraw
    im = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(im)
    for y in range(10, size[1] - 10, 12):
        left = 0 if edge == "left" else 8
        d.line([(left, y), (size[0] - 8, y)], fill=(20, 20, 20), width=2)
    return im


def test_a_crop_that_ends_on_ink_at_the_edge_says_the_text_may_be_cut(tmp_path, capsys):
    from PIL import Image
    _inked(edge="left").save(tmp_path / "0001.jpg")
    assert cli.main(["crop", str(tmp_path / "0001.jpg"), "--box", "0,0,100,150"]) == 0
    err = capsys.readouterr().err
    assert "left edge of 0001.jpg is the edge of the image and ink runs into it" in err
    assert "not widened" in err


def test_a_crop_with_a_margin_says_nothing(tmp_path, capsys):
    _inked().save(tmp_path / "0001.jpg")
    assert cli.main(["crop", str(tmp_path / "0001.jpg"), "--box", "8,8,80,120"]) == 0
    assert "edge of the image" not in capsys.readouterr().err


def test_the_warning_names_every_edge_that_loses_text():
    from gwt_fetch import crop
    im = _inked(edge="left")
    assert crop.edge_warning(im, (0, 0, 100, 150)) == ["left"]
    assert crop.edge_warning(im, (0, 0, 120, 160)) == ["left"]
    assert crop.edge_warning(im, (8, 8, 80, 100)) == []
    from PIL import Image, ImageDraw
    bottom = Image.new("RGB", (120, 160), "white")
    ImageDraw.Draw(bottom).line([(0, 159), (119, 159)], fill=(20, 20, 20), width=1)
    assert crop.edge_warning(bottom, (0, 0, 120, 160)) == ["bottom"]


def _record_page(size=(120, 160)):
    """Una pagina inventada con lineas, para cortar y registrar."""
    from PIL import Image, ImageDraw
    im = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(im)
    for y in range(10, size[1] - 10, 12):
        d.line([(8, y), (size[0] - 8, y)], fill=(20, 20, 20), width=2)
    return im


def test_every_piece_leaves_the_record_of_what_was_done_to_it(tmp_path):
    """El registro de la transformacion: caja, rotacion y receta, al lado de los recortes."""
    import hashlib
    import json
    _record_page().save(tmp_path / "0001.jpg")
    assert cli.main(["crop", str(tmp_path / "0001.jpg"), "--box", "8,8,60,80", "--rotate", "180",
                     "--contrast", "1.5"]) == 0
    record = json.loads((tmp_path / "transforms.json").read_text())
    stem = "0001_box-8-8-60-80_c1.5_r180"
    assert record[stem]["box"] == [8, 8, 60, 80]
    assert record[stem]["rotate"] == 180
    assert record[stem]["recipe"] == {"contrast": 1.5, "rotate": 180}
    assert record[stem]["source_sha256"] == hashlib.sha256((tmp_path / "0001.jpg").read_bytes()).hexdigest()
    assert record[stem]["file"] == f"{stem}.jpg"


def test_a_second_cut_adds_to_the_record_instead_of_replacing_it(tmp_path):
    import json
    _record_page().save(tmp_path / "0001.jpg")
    assert cli.main(["crop", str(tmp_path / "0001.jpg"), "--box", "8,8,60,80"]) == 0
    assert cli.main(["crop", str(tmp_path / "0001.jpg"), "--box", "8,80,60,60"]) == 0
    record = json.loads((tmp_path / "transforms.json").read_text())
    assert sorted(record) == ["0001_box-8-8-60-80", "0001_box-8-80-60-60"]


# ---------------------------------------------------------------- the position grid and the scale

def table(folder):
    with open(folder / "marks.tsv", newline="", encoding="utf-8") as fh:
        return list(__import__("csv").DictReader(fh, delimiter="\t"))


def test_a_marked_piece_keeps_the_plain_one_and_adds_its_own(tmp_path, page):
    """The flows that consume the pieces as they are (a fan chart, a contact sheet) never see the ruler."""
    assert crop.run(args([page], box="100,200,1500,800")) == 0
    plain = (tmp_path / "0001_pag-1_box-100-200-1500-800.jpg").read_bytes()
    assert crop.run(args([page], box="100,200,1500,800", marks="3x2")) == 0
    assert (tmp_path / "0001_pag-1_box-100-200-1500-800.jpg").read_bytes() == plain
    marked = tmp_path / "0001_pag-1_box-100-200-1500-800_marks.jpg"
    assert marked.is_file()
    assert size(marked) == (1500, 800 + crop.BAND + crop.CITE_BAND), "the scale bar and the citation sit in bands added under the piece"


def test_the_marks_table_names_every_position_in_the_piece_and_in_the_page(tmp_path, page):
    assert crop.run(args([page], box="100,200,1500,800", marks="3x2")) == 0
    rows = table(tmp_path)
    marks = [r for r in rows if r["kind"] == "mark"]
    assert [r["mark"] for r in marks] == ["P1", "P2", "P3", "P4", "P5", "P6"]
    first = marks[0]
    assert (first["x"], first["y"]) == ("250", "200"), "P1 is the centre of the first cell of the piece"
    assert (first["src_x"], first["src_y"]) == ("350", "400"), "and it is the same point of the page"
    assert (first["cell_w"], first["cell_h"]) == ("500", "400")


def test_a_mark_names_the_same_patch_the_grid_tile_of_that_spec_cuts(page):
    """A mark and a tile of the same spec have to be the same rectangle, or citing P3 and cutting r2c1 disagree."""
    _, box = crop.grid((1500, 800), 3, 2, 0.0)[0]
    mark = crop.marks_of((1500, 800), 3, 2)[0]
    assert mark["cell"] == box
    assert (mark["x"], mark["y"]) == (box[0] + box[2] // 2, box[1] + box[3] // 2)


def test_the_distance_between_two_marks_is_pixels_and_letters(tmp_path, page, capsys):
    """The pierre/nicolas test: two marks and a distance, instead of an eye."""
    assert crop.run(args([page], box="100,200,1500,800", marks="3x2", between="P1,P2", letter_height=30)) == 0
    row = [r for r in table(tmp_path) if r["kind"] == "distance"][0]
    assert row["mark"] == "P1->P2" and row["px"] == "500.0" and row["letters"] == "16.7"
    assert "500.0 px" in capsys.readouterr().out


def test_a_mark_that_is_not_on_the_piece_says_which_ones_are(tmp_path, page):
    with pytest.raises(SystemExit) as exc:
        crop.run(args([page], box="100,200,1500,800", marks="3x2", between="P1,P9"))
    assert "P9" in str(exc.value) and "P1, P2, P3" in str(exc.value)


def test_between_with_three_marks_is_refused_before_anything_is_written(tmp_path, page):
    """Tres marcas desbordaban el desempaquetado dentro de _mark_one, con la pieza ya escrita a medias."""
    with pytest.raises(SystemExit) as exc:
        crop.run(args([page], box="100,200,1500,800", marks="3x2", between="P1,P2,P3"))
    assert "exactly two marks" in str(exc.value)
    assert list(tmp_path.glob("*.jpg")) == [], "un --between malo dejo una pieza escrita"


def test_between_without_marks_is_refused_before_anything_is_cut(tmp_path, page):
    with pytest.raises(SystemExit) as exc:
        crop.run(args([page], box="100,200,1500,800", between="P1,P2"))
    assert "--marks" in str(exc.value)


def test_the_table_is_rewritten_and_not_appended(tmp_path, page):
    for _ in range(2):
        assert crop.run(args([page], box="100,200,1500,800", marks="3x2")) == 0
    rows = table(tmp_path)
    assert len([r for r in rows if r["kind"] == "mark"]) == 6, "a second run wrote the same marks twice"


def test_a_piece_cut_before_the_flag_still_gets_its_ruler(tmp_path, page):
    """A folder read last night has its pieces already: asking for the grid now has to work on them."""
    assert crop.run(args([page], box="100,200,1500,800")) == 0
    assert not (tmp_path / "0001_pag-1_box-100-200-1500-800_marks.jpg").exists()
    assert crop.run(args([page], box="100,200,1500,800", marks="3x2")) == 0
    assert (tmp_path / "0001_pag-1_box-100-200-1500-800_marks.jpg").is_file()
    assert len([r for r in table(tmp_path) if r["kind"] == "mark"]) == 6


def test_the_scale_bar_carries_a_round_length_that_fits_the_piece():
    assert crop.bar_length(4000) == 1000
    assert crop.bar_length(300) == 100
    assert crop.bar_length(60) == 25, "a narrow piece still gets a bar, a short one"


# ---------------------------------------------------------------- the citation on every piece

def record(folder):
    return __import__("json").loads((folder / crop.TRANSFORMS).read_text())


def test_every_piece_carries_its_citation_in_a_band_below_it(tmp_path, page):
    """Un recorte sin su cita no es recorte: la banda va debajo, nunca sobre la tinta."""
    assert crop.run(args([page], box="100,200,1500,800")) == 0
    piece = tmp_path / "0001_pag-1_box-100-200-1500-800.jpg"
    assert size(piece) == (1500, 800 + crop.CITE_BAND)
    assert record(tmp_path)[piece.stem]["cite"] == {"cote": "", "ark": ""}


def test_the_citation_is_the_line_the_reader_can_copy(tmp_path):
    assert crop.citation(120, 300, 1600, 900, 0.8) == "x,y,w,h 120,300,1600,900  K 0.8"
    assert crop.citation(120, 300, 1600, 900, 2, "4 E 057/20") == "cote 4 E 057/20  x,y,w,h 120,300,1600,900  K 2"
    assert crop.citation(1, 2, 3, 4, 1, "4 E 057/20", "vtaDEMO") == \
        "cote 4 E 057/20  ark vtaDEMO  x,y,w,h 1,2,3,4  K 1"


def test_the_cote_and_the_ark_reach_the_piece_and_its_record(tmp_path, page):
    assert crop.run(args([page], box="100,200,1500,800")) == 0
    plain = (tmp_path / "0001_pag-1_box-100-200-1500-800.jpg").read_bytes()
    other = tmp_path / "otra"
    assert crop.run(args([page], box="100,200,1500,800", cote="4 E 057/20", ark="vtaDEMO", out=str(other))) == 0
    cited = (other / "0001_pag-1_box-100-200-1500-800.jpg").read_bytes()
    assert cited != plain, "la cita no llego a la imagen"
    assert record(other)["0001_pag-1_box-100-200-1500-800"]["cite"] == {"cote": "4 E 057/20", "ark": "vtaDEMO"}


def test_no_cite_writes_the_plain_piece(tmp_path, page):
    assert crop.run(args([page], box="100,200,1500,800", no_cite=True)) == 0
    piece = tmp_path / "0001_pag-1_box-100-200-1500-800.jpg"
    assert size(piece) == (1500, 800), "el recorte va sin banda cuando se pide"
    assert record(tmp_path)[piece.stem]["cite"] is None


def test_the_scale_reaches_the_citation_and_replay_reproduces_the_piece(tmp_path, page, capsys):
    """K es la pieza sobre su caja, y `replay` tiene que volver a escribir los mismos bytes con su cita."""
    from gwt_fetch import replay
    assert crop.run(args([page], box="100,200,750,400", scale=2)) == 0
    stem = "0001_pag-1_box-100-200-750-400_s2"
    assert size(tmp_path / (stem + ".jpg")) == (1500, 800 + crop.CITE_BAND)
    status = {row["file"]: row["status"] for row in replay.replay(str(tmp_path))}
    assert status[stem + ".jpg"] == "same bytes", status


def test_a_narrow_piece_wraps_its_citation_instead_of_losing_its_end(tmp_path, page):
    """Una pieza de 200 px no cabe la linea entera: si se corta, se pierde justo la caja y la K."""
    assert crop.run(args([page], box="40,60,200,400", cote="4 E 057/20", ark="vtaDEMO0000000001")) == 0
    piece = tmp_path / "0001_pag-1_box-40-60-200-400.jpg"
    with Image.open(piece) as im:
        assert im.width == 200
        band = im.height - 400
    assert band > crop.CITE_BAND, "la cita no se envolvio: la banda sigue teniendo una sola linea"
    assert band == crop.CITE_PAD + crop.CITE_LINE * 3, band


def test_the_citation_lines_keep_every_field_and_fit_the_piece():
    text = crop.citation(40, 60, 200, 400, 1, "4 E 057/20", "vtaDEMO0000000001")
    lines = crop.cite_lines(text, 200)
    assert len(lines) > 1
    assert " ".join(lines).split() == text.split(), "envolver no puede perder ni cambiar ningun campo"
    wide = crop.cite_lines(text, 4000)
    assert len(wide) == 1 and wide[0] == text


def test_a_field_wider_than_the_piece_keeps_its_end_and_its_vta():
    """El ark impreso como URL entera no cabe en una pieza de 200 px: lo que se va es el principio, no el vta..."""
    url = "https://www.archives41.fr/ark:/57457/vtaDEMO0000000001"
    text = crop.citation(40, 60, 200, 400, 1, "4 E 057/20", url)
    lines = crop.cite_lines(text, 200)
    assert all(len(line) <= 60 for line in lines)
    cut = [line for line in lines if line.startswith("…")]
    assert cut, "ningun campo se trunco"
    assert cut[0].endswith("vtaDEMO0000000001"), cut[0]
    assert "ark" in cut[0] or cut[0].startswith("…vta"), cut[0]


def test_the_truncation_measures_with_the_font_and_leaves_room_for_the_ellipsis():
    from PIL import Image, ImageDraw
    measure = ImageDraw.Draw(Image.new("RGB", (1, 1))).textlength
    wide = "https://www.archives41.fr/ark:/57457/vtaDEMO0000000001"
    fitted = crop._fit(wide, 120, measure)
    assert fitted.startswith("…") and fitted.endswith("vtaDEMO0000000001")
    assert measure(fitted) <= 120
    assert crop._fit("x,y,w,h 40,60,200,400", 4000, measure) == "x,y,w,h 40,60,200,400"
