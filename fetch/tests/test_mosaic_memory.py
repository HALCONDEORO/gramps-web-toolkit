"""A join whose canvas would not fit the memory budget stops before it opens a single tile.

Raising --tiles-budget asks for more tiles of a region, and more tiles of a big region are a canvas
the machine cannot hold: the join then dies with a memory error after the tiles were downloaded. The
size is known from the descriptor, so the run can stop first and say what it would have needed.
"""
import pytest

from gwt_fetch.mosaic import (CANVAS_BYTES_PER_PIXEL, MEMORY_BUDGET, canvas_bytes, check_memory, descriptor)

IMAGE_XML = """<?xml version="1.0" encoding="utf-8"?>
<Image TileSize="256" Overlap="1" Format="jpg" ServerFormat="Default" xmlns="http://schemas.microsoft.com/deepzoom/2009">
  <Size Width="8000" Height="6000" />
</Image>
"""


def test_the_canvas_costs_three_bytes_a_pixel():
    assert canvas_bytes(1000, 500) == 1000 * 500 * CANVAS_BYTES_PER_PIXEL


def test_a_region_that_fits_the_budget_passes():
    check_memory((0, 0, 1000, 1000), 64 << 20)  # 3 MB of canvas


def test_a_region_over_the_budget_names_the_size_and_what_it_needs():
    with pytest.raises(SystemExit) as caught:
        check_memory((0, 0, 8000, 6000), 64 << 20)  # 137 MiB of canvas
    said = str(caught.value)
    assert "8000x6000" in said and "MiB a join may hold" in said and "--memory-budget" in said


def test_the_default_budget_is_a_gigabyte():
    assert MEMORY_BUDGET == 1024 << 20


def test_the_join_stops_before_opening_tiles_when_the_canvas_is_too_big(tmp_path):
    """A whole 8000x6000 image at 1 MiB of budget: refused, and no output file is created."""
    import types
    from gwt_fetch import mosaic

    xml = tmp_path / "image.xml"
    xml.write_text(IMAGE_XML)
    args = types.SimpleNamespace(descriptor=str(xml), region="0,0,8000,6000", level=None,
                                 tiles=str(tmp_path / "tiles"),  # the join, not the listing
                                 out=str(tmp_path / "out.png"), tiles_budget=1200, memory_budget=1,
                                 detect_overlap=False, blend=False, no_meta=True, dry_run=False)
    with pytest.raises(SystemExit) as caught:
        mosaic.mosaic(args)
    assert "MiB a join may hold" in str(caught.value)
    assert not (tmp_path / "out.png").exists()
