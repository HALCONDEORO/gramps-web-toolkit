"""gwt-fetch tiles: the routes of an archive, from invented fixtures, with no network."""
import json
from pathlib import Path

import pytest

from gwt_fetch import tiles

Image = pytest.importorskip("PIL.Image")


class Answer:
    def __init__(self, status=200, body=b"", ctype="image/jpeg"):
        self.status_code = status
        self.content = body
        self.headers = {"Content-Type": ctype}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise IOError(f"HTTP {self.status_code}")


class Fake:
    """A client that answers from a table of address -> Answer, and remembers what it was asked for."""

    def __init__(self, pages):
        self.pages = dict(pages)
        self.asked = []

    def get(self, url, **kw):
        self.asked.append(url)
        return self.pages.get(url, Answer(404, b"", "text/html"))

    def json(self, url, **kw):
        answer = self.get(url, **kw)
        answer.raise_for_status()
        return json.loads(answer.content)

    def text(self, url, **kw):
        answer = self.get(url, **kw)
        answer.raise_for_status()
        return answer.content.decode("utf-8")


def png(image):
    import io

    buf = io.BytesIO()
    image.save(buf, "PNG")
    return buf.getvalue()


def deep_zoom(tmp_path, size=(300, 200), tile=100, overlap=1):
    """A noise page, its image.xml and the tiles of its deepest level, written the way a deep zoom writes them."""
    page = Image.effect_noise(size, 60).convert("RGB")
    (tmp_path / "image.xml").write_text(
        f'<Image TileSize="{tile}" Overlap="{overlap}" Format="png">'
        f'<Size Width="{size[0]}" Height="{size[1]}"/></Image>')
    route = tiles.Ad37Route(str(tmp_path), {"width": size[0], "height": size[1], "tile": tile,
                                            "overlap": overlap, "format": "png"})
    paths = {}
    for col, row in route.grid((0, 0, *size)):
        (tmp_path / str(route.levels)).mkdir(parents=True, exist_ok=True)
        box = (max(0, col * tile - overlap), max(0, row * tile - overlap),
               min(size[0], (col + 1) * tile + overlap), min(size[1], (row + 1) * tile + overlap))
        path = tmp_path / str(route.levels) / f"{col}_{row}.png"
        page.crop(box).save(path)
        paths[(col, row)] = path
    return page, route, paths


def test_the_catalogue_is_read_and_every_row_holds_its_shape():
    rows = tiles.catalogue()
    names = [row["name"] for row in rows]
    assert {"ad37-iiif", "murcia", "touraine-images"} <= set(names)
    for row in rows:
        assert row["kind"] in tiles.KINDS
        assert row["pattern"].startswith("https://")


def test_a_row_that_names_no_field_is_refused_where_it_is_read(tmp_path):
    (tmp_path / "bad.json").write_text(json.dumps({"name": "bad", "host": "example.org", "kind": "xywh",
                                                   "pattern": "https://example.org/{id}.jpg",
                                                   "tile_pattern": "plain"}))
    with pytest.raises(ValueError, match="names no"):
        tiles.catalogue(tmp_path)


def test_a_kind_the_code_does_not_know_is_refused_by_name(tmp_path):
    (tmp_path / "bad.json").write_text(json.dumps({"name": "bad", "host": "example.org", "kind": "carrier-pigeon",
                                                   "pattern": "https://example.org/{id}"}))
    with pytest.raises(ValueError, match="carrier-pigeon"):
        tiles.catalogue(tmp_path)


def test_two_rows_with_one_name_are_refused(tmp_path):
    row = {"name": "same", "host": "example.org", "kind": "plain", "pattern": "https://example.org/{id}"}
    (tmp_path / "one.json").write_text(json.dumps(row))
    (tmp_path / "two.json").write_text(json.dumps(row))
    with pytest.raises(ValueError, match="already in the catalogue"):
        tiles.catalogue(tmp_path)


def test_a_page_address_finds_its_route_and_a_query_does_not_hide_it():
    rows = tiles.catalogue()
    assert tiles.pick("https://archives.touraine.fr/images/9f8a1b2c-1111-2222-3333-444455556666.jpg",
                      rows)["name"] == "touraine-images"
    assert tiles.pick("https://archivo.murcia.es/fondos/pdf.raw?query=id%3A%220001417464%22&page=55&jpeg=true",
                      rows)["name"] == "murcia"
    assert tiles.pick("https://example.org/nothing/here.jpg", rows) is None


def test_a_tile_is_the_region_its_column_and_row_cover():
    route = tiles.IiifRoute("https://example.org/iiif/demo", {"width": 1000, "height": 800})
    assert route.levels == 10
    assert route.tile_size == 256
    assert route.grid((0, 0, 1000, 800)) == [(c, r) for r in range(4) for c in range(4)]
    assert route.tile_box(10, 2, 1) == (512, 256, 256, 256)
    assert route.tile_url(10, 2, 1) == "https://example.org/iiif/demo/512,256,256,256/256,/0/default.jpg"


def test_a_box_that_ends_mid_tile_keeps_the_tile_it_touches():
    route = tiles.IiifRoute("https://example.org/iiif/demo", {"width": 1000, "height": 800})
    assert route.grid((250, 0, 10, 10)) == [(0, 0), (1, 0)]
    assert route.grid((255, 0, 1, 1)) == [(0, 0)]
    assert route.grid((256, 0, 1, 1)) == [(1, 0)]


def test_a_box_that_ends_exactly_at_a_tile_edge_does_not_reach_the_next_tile():
    route = tiles.IiifRoute("https://example.org/iiif/demo", {"width": 1000, "height": 800})
    assert route.grid((0, 0, 256, 256)) == [(0, 0)]


def test_a_lower_level_keeps_a_column_a_box_only_touches_by_a_fraction():
    route = tiles.IiifRoute("https://example.org/iiif/demo", {"width": 1000, "height": 800})
    assert route.scale(8) == 4
    assert route.grid((1020, 0, 6, 6), 8) == [(0, 0), (1, 0)]


def test_a_lower_level_is_one_pixel_of_the_page_twice(tmp_path):
    _, route, _ = deep_zoom(tmp_path)
    assert route.levels == 9
    assert route.scale(9) == 1
    assert route.scale(7) == 4
    assert route.tile_box(7, 1, 0) == (400, 0, 400, 400)


def test_the_tiles_of_a_page_rebuild_the_box_pixel_for_pixel(tmp_path):
    page, route, paths = deep_zoom(tmp_path)
    got = route.assemble(paths, (50, 60, 200, 120))
    assert got.tobytes() == page.crop((50, 60, 250, 180)).tobytes()


def test_the_whole_page_from_its_tiles_is_the_whole_image(tmp_path):
    page, route, paths = deep_zoom(tmp_path)
    assert route.assemble(paths, (0, 0, page.width, page.height)).tobytes() == page.tobytes()


def test_the_fragment_crop_is_the_pixels_the_server_sends(tmp_path):
    page = Image.effect_noise((400, 300), 60).convert("RGB")
    route = tiles.XywhRoute("https://archives.touraine.fr/images/demo.jpg")
    box = (50, 40, 120, 80)
    assert route.region_url(box) == "https://archives.touraine.fr/images/demo.jpg#xywh=50,40,120,80"
    served = page.crop((50, 40, 170, 120))  # what a server that honours the fragment sends
    assert route.crop(page, box).tobytes() == served.tobytes()


def test_a_cut_past_the_page_is_refused():
    route = tiles.XywhRoute("https://archives.touraine.fr/images/demo.jpg")
    with pytest.raises(ValueError, match="reaches past"):
        route.crop(Image.new("RGB", (100, 100), "white"), (90, 90, 20, 20))


def test_one_fixture_two_routes_and_no_flag_to_tell_them_apart():
    info = json.dumps({"width": 1200, "height": 900, "tiles": [{"width": 512}]}).encode()
    iiif = tiles.detect(Fake({"https://example.org/book/info.json": Answer(200, info, "application/json")}),
                        "https://example.org/book")
    plain = tiles.detect(Fake({}), "https://example.org/book")
    assert isinstance(iiif, tiles.IiifRoute) and iiif.size == (1200, 900) and iiif.tile_size == 512
    assert isinstance(plain, tiles.PlainRoute) and plain.kind == "plain"
    assert plain.region_url((0, 0, 10, 10)) == "https://example.org/book"


def test_a_base_that_carries_a_query_keeps_it_when_its_info_json_is_asked_for():
    base = "https://example.org/fondos/pdf.raw?query=id%3A1&page=55&jpeg=true"
    assert tiles.info_url(base) == "https://example.org/fondos/pdf.raw/info.json?query=id%3A1&page=55&jpeg=true"
    route = tiles.detect(Fake({tiles.info_url(base): Answer(404, b"", "text/html")}), base)
    assert isinstance(route, tiles.PlainRoute)


def test_a_refusal_is_not_a_plain_route():
    with pytest.raises(tiles.Refused, match="403"):
        tiles.detect(Fake({"https://example.org/book/info.json": Answer(403, b"", "text/html")}),
                     "https://example.org/book")


def test_a_manifest_row_finds_the_image_service_it_names():
    manifest = {"@type": "Manifest", "sequences": [{"canvases": [{
        "@id": "https://example.org/iiif/demo/canvas/1",
        "images": [{"resource": {"@id": "https://example.org/iiif/demo/full/max/0/default.jpg",
                                 "service": {"@id": "https://example.org/iiif/demo",
                                             "profile": "http://iiif.io/api/image/2/level2.json"}}}]}]}]}
    info = json.dumps({"width": 1000, "height": 800}).encode()
    client = Fake({"https://example.org/iiif/demo/manifest.json": Answer(200, json.dumps(manifest).encode(),
                                                                          "application/json"),
                   "https://example.org/iiif/demo/info.json": Answer(200, info, "application/json")})
    route = tiles.route_for("https://example.org/iiif/demo/manifest.json", client,
                            [{"name": "demo", "host": "example.org", "kind": "iiif",
                              "pattern": "https://example.org/iiif/{ark}/manifest.json"}])
    assert isinstance(route, tiles.IiifRoute)
    assert route.base == "https://example.org/iiif/demo"
    assert route.size == (1000, 800)


def test_a_tile_address_answers_image_challenge_or_refusal():
    tile = png(Image.effect_noise((300, 200), 60))
    client = Fake({
        "https://example.org/t.png": Answer(200, tile, "image/png"),
        "https://example.org/login.png": Answer(200, b"<html>entrez</html>", "text/html"),
        "https://example.org/blocked.png": Answer(403, b"", "text/html"),
    })
    assert tiles.probe(client, "https://example.org/t.png")[0] == "image"
    assert tiles.probe(client, "https://example.org/login.png")[0] == "challenge"
    assert tiles.probe(client, "https://example.org/blocked.png")[0] == "refused"
    assert tiles.probe(client, "https://example.org/missing.png")[0] == "absent"


def test_the_error_image_is_a_challenge_not_a_tile():
    error = png(Image.new("RGB", (256, 256), "white"))
    client = Fake({"https://example.org/e.png": Answer(200, error, "image/png")})
    assert tiles.probe(client, "https://example.org/e.png")[0] == "challenge"


def test_a_level_that_comes_back_black_is_said_as_black_and_not_as_a_tile():
    # el nivel 12 de un film sale negro: la direccion contesta 200 con una imagen valida y no hay nada que leer
    black = png(Image.new("RGB", (300, 200), "black"))     # 256x256 es la imagen de error, no una losa negra
    client = Fake({"https://example.org/black.png": Answer(200, black, "image/png")})
    kind, says = tiles.probe(client, "https://example.org/black.png")
    assert kind == "black"
    assert "almost all black" in says and "a level shallower" in says
    assert "negative" in says          # una losa negra tambien puede ser un negativo: se dice, no se decide


def test_a_page_tile_with_ink_is_still_an_image():
    page = png(Image.effect_noise((300, 200), 60))          # 256x256 es la imagen de error del servidor
    client = Fake({"https://example.org/page.png": Answer(200, page, "image/png")})
    assert tiles.probe(client, "https://example.org/page.png")[0] == "image"


def test_the_black_verdict_needs_the_pixels_and_says_nothing_without_them(monkeypatch):
    # sin Pillow no se puede medir: el veredicto se queda en "image" en vez de inventarse un negro
    black = png(Image.new("RGB", (300, 200), "black"))
    client = Fake({"https://example.org/black.png": Answer(200, black, "image/png")})
    monkeypatch.setattr(tiles, "mean_grey", lambda data: None)
    assert tiles.probe(client, "https://example.org/black.png")[0] == "image"


def test_the_probe_asks_the_first_tile_and_the_middle_one():
    box = [(c, r) for r in range(3) for c in range(4)]
    # el margen negro del fotograma cae en la primera losa; la del centro dice si la pagina tiene tinta
    assert tiles.probe_tiles(box) == [box[0], box[6]]
    assert tiles.probe_tiles([(0, 0)]) == [(0, 0)]


def test_black_is_only_said_when_every_tile_asked_is_black():
    assert tiles.probe_verdict(["black", "black"]) == "black"
    assert tiles.probe_verdict(["black", "image"]) == "image"    # una pagina legible con margen negro no es un nivel negro
    assert tiles.probe_verdict(["image", "black"]) == "image"
    assert tiles.probe_verdict(["black", "challenge"]) == "other"
    assert tiles.probe_verdict([]) == "other"


def test_a_challenge_on_one_tile_wins_over_a_good_tile_beside_it():
    # antes un reto salia 1 aunque la otra losa fuera una imagen: el reto manda, no se lee mas alla
    assert tiles.probe_verdict(["challenge", "image"]) == "other"
    assert tiles.probe_verdict(["image", "challenge"]) == "other"
    assert tiles.probe_verdict(["unclear", "image"]) == "other"
    assert tiles.probe_verdict(["image", "black"]) == "image"


class LevelRoute:
    """A route whose tiles answer by level: enough to test the walk down without an archive behind it."""
    kind = "stub"
    levels = 5

    def __init__(self, name="demo-film"):
        self._name = name

    @property
    def name(self):
        return self._name

    def grid(self, box, level=None):
        return [(0, 0), (1, 1)]

    def tile_url(self, level, col, tile_row, fmt="jpg"):
        return f"https://example.org/l{level}.png"


def level_client(per_level):
    """A client that answers each level with the kind of tile the table says: black, ink, or a challenge page."""
    black = png(Image.new("RGB", (300, 200), "black"))
    ink = png(Image.effect_noise((300, 200), 60))
    pages = {}
    for level, kind in per_level.items():
        url = f"https://example.org/l{level}.png"
        if kind == "black":
            pages[url] = Answer(200, black, "image/png")
        elif kind == "image":
            pages[url] = Answer(200, ink, "image/png")
        elif kind == "challenge":
            pages[url] = Answer(200, b"<html>entrez</html>", "text/html")
    return Fake(pages)


def asked_levels(client):
    return sorted({url.rsplit("/l", 1)[1].split(".", 1)[0] for url in client.asked})


def test_the_walk_stops_at_the_deepest_level_that_has_ink(capsys):
    # los dos niveles mas hondos salen negros y el de debajo tiene la pagina: ahi para, y no sigue bajando
    client = level_client({5: "black", 4: "black", 3: "image", 2: "image"})
    assert tiles.deepest_walk(LevelRoute(), (0, 0, 300, 200), 5, client) == 0
    assert asked_levels(client) == ["3", "4", "5"]
    out = capsys.readouterr().out
    assert "deepest useful level: 3" in out
    assert "level 5: black" in out and "level 3: image" in out


def test_a_challenge_stops_the_walk_instead_of_being_walked_past(capsys):
    # con un reto delante no se lee mas alla: el nivel de debajo ni se pregunta, aunque tuviera tinta
    client = level_client({5: "black", 4: "challenge", 3: "image"})
    assert tiles.deepest_walk(LevelRoute(), (0, 0, 300, 200), 5, client) == 1
    assert asked_levels(client) == ["4", "5"]
    assert "no useful level" in capsys.readouterr().out


def test_a_level_with_ink_one_step_above_the_floor_is_still_found():
    # el nivel 0 es la pagina entera en una losa: tambien cuenta, y la vuelta no se queda a medias
    client = level_client({1: "black", 0: "image"})
    assert tiles.deepest_walk(LevelRoute(), (0, 0, 300, 200), 1, client) == 0
    assert asked_levels(client) == ["0", "1"]


def test_the_level_measured_before_is_where_the_walk_starts(tmp_path, capsys):
    # ya medido en otra vuelta: no se vuelven a pedir los niveles negros de arriba
    tiles.remember_level(tmp_path, "demo-film", 3)
    client = level_client({5: "black", 4: "black", 3: "image"})
    assert tiles.deepest_walk(LevelRoute(), (0, 0, 300, 200), 5, client, remember=tmp_path) == 0
    assert asked_levels(client) == ["3"]
    assert "measured earlier" in capsys.readouterr().out


def test_a_level_measured_before_that_is_black_now_is_walked_past_and_the_note_replaced(tmp_path):
    # una nota vieja no es una respuesta: el nivel se pregunta otra vez y lo que diga el archivo hoy manda
    tiles.remember_level(tmp_path, "demo-film", 3)
    client = level_client({3: "black", 2: "image"})
    assert tiles.deepest_walk(LevelRoute(), (0, 0, 300, 200), 3, client, remember=tmp_path) == 0
    assert asked_levels(client) == ["2", "3"]
    assert tiles.remembered_level(tmp_path, "demo-film") == 2


def test_a_note_that_cannot_be_read_is_not_an_answer(tmp_path):
    assert tiles.remembered_level(tmp_path, "demo-film") is None          # no hay fichero: no hay nota
    (tmp_path / "tiles-levels.json").write_text("{no es json", encoding="utf-8")
    assert tiles.remembered_level(tmp_path, "demo-film") is None
    (tmp_path / "tiles-levels.json").write_text(json.dumps({"demo-film": {"level": "3"}}), encoding="utf-8")
    assert tiles.remembered_level(tmp_path, "demo-film") is None          # un nivel que no es un numero no vale


def test_the_note_keeps_the_other_pages_and_is_written_in_one_piece(tmp_path):
    tiles.remember_level(tmp_path, "otro-film", 4, clock=lambda: 0)
    tiles.remember_level(tmp_path, "demo-film", 2, clock=lambda: 0)
    data = json.loads((tmp_path / "tiles-levels.json").read_text(encoding="utf-8"))
    assert data["otro-film"]["level"] == 4 and data["demo-film"]["level"] == 2
    assert not list(tmp_path.glob("*.part"))                              # sin restos de la escritura


def test_a_flag_that_depends_on_another_is_refused_not_ignored():
    # una bandera aceptada y no usada deja creer que hizo algo: se rechaza con 2, como las demas del repo
    def flags(**kw):
        base = {"remember": None, "deepest": False, "probe": False, "levels": None}
        base.update(kw)
        return type("A", (), base)()

    assert tiles.flag_problem(flags()) is None
    assert "--remember" in tiles.flag_problem(flags(remember="/tmp/x"))
    assert "--probe" in tiles.flag_problem(flags(deepest=True, probe=True))
    assert "--levels" in tiles.flag_problem(flags(levels=3))
    assert tiles.flag_problem(flags(deepest=True, remember="/tmp/x", levels=3)) is None


def test_the_walk_stops_at_the_cap_and_says_where_to_carry_on(capsys):
    # el archivo contesta unas pocas peticiones por minuto: una vuelta honda sin tope se come un reto a mitad
    client = level_client({5: "black", 4: "black", 3: "image"})
    assert tiles.deepest_walk(LevelRoute(), (0, 0, 300, 200), 5, client, max_levels=2) == 1
    assert asked_levels(client) == ["4", "5"]
    out = capsys.readouterr().out
    assert "stopped after 2 level(s)" in out and "--level 3" in out
