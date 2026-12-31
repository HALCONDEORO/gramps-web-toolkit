"""A preset may set the numbers a local stretch reads with: the tiles and the clip of a series.

A register photographed through a shadow wants a finer grid and a tighter clip than one flat under the
camera, and that is data about the series, not code.
"""
import pytest
from PIL import Image

from gwt_fetch import enhance
from gwt_fetch.enhance import CLAHE_CLIP, CLAHE_TILES, PARAMETERS, clahe, read_presets


def page(size=(64, 48)):
    """A page that is dark on the left and light on the right: one global stretch cannot fix it."""
    im = Image.new("L", size, 255)
    for x in range(size[0]):
        for y in range(size[1]):
            im.putpixel((x, y), 30 + int(200 * x / size[0]) + (y % 3))
    return im


def test_a_preset_may_set_the_tiles_and_the_clip(tmp_path):
    path = tmp_path / "presets.json"
    path.write_text('{"sombra": {"clahe_tiles": 8, "clahe_clip": 1.5}}')
    assert read_presets(path) == {"sombra": {"clahe_tiles": 8, "clahe_clip": 1.5}}
    assert "clahe_tiles" in PARAMETERS and "clahe_clip" in PARAMETERS


@pytest.mark.parametrize("bad", ['{"x": {"clahe_tiles": 40}}', '{"x": {"clahe_clip": 0.1}}',
                                 '{"x": {"clahe_tiles": true}}'])
def test_a_preset_out_of_range_is_refused_by_name(tmp_path, bad):
    path = tmp_path / "presets.json"
    path.write_text(bad)
    with pytest.raises(ValueError) as caught:
        read_presets(path)
    assert "clahe_" in str(caught.value)


def test_the_numbers_of_the_preset_are_the_ones_the_stretch_uses():
    """Two presets over one page do not give the same pixels: the grid is not ignored."""
    fine = clahe(page(), 8, 1.5)
    coarse = clahe(page(), CLAHE_TILES, CLAHE_CLIP)
    assert fine.tobytes() != coarse.tobytes()


def _saved_page(tmp_path, name="0001.png"):
    """A page on disk, which is what the run reads: the spy below has to be reached through the real path."""
    path = tmp_path / name
    page().save(path)
    return path


def test_the_run_builds_the_stretch_with_the_presets_grid_and_clip(tmp_path, monkeypatch):
    """The numbers the preset names are the ones the stretch is built with, not the module's defaults."""
    _saved_page(tmp_path)
    preset = tmp_path / "presets.json"
    preset.write_text('{"sombra": {"clahe_tiles": 8, "clahe_clip": 1.5}}')
    seen = {}
    real = enhance.clahe

    def spy(im, tiles=enhance.CLAHE_TILES, clip=enhance.CLAHE_CLIP):
        seen.update(tiles=tiles, clip=clip)
        return real(im, tiles, clip)

    monkeypatch.setattr(enhance, "clahe", spy)
    args = type("A", (), {"folder": str(tmp_path), "mode": "clahe", "out": None, "apply": False, "json": False,
                          "preset": str(preset), "preset_name": None})()
    assert enhance.run(args, None) == 0
    assert seen == {"tiles": 8, "clip": 1.5}, seen
