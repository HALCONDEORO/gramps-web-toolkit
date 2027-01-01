"""gwt-fan: the PNG colour and size checks without Pillow. Invented PNGs built here, no network, no library."""
import struct
import unittest
import zlib

import gwt_fan as F


def make_png(width, height, rows, colour=2, depth=8, interlace=0, filters=False):
    """A PNG of RGB rows (or grey rows when colour=0), invented here: the toolkit reads it with the standard library."""
    raw = bytearray()
    previous = [0] * (width * (3 if colour == 2 else 1))
    for row in rows:
        line = []
        for cell in row:
            line.extend(cell if isinstance(cell, tuple) else (cell,))
        raw.append(0 if not filters else 1)                 # filter 0, or 1 (Sub) when asked for
        if filters:
            for i, value in enumerate(line):
                left = line[i - (3 if colour == 2 else 1)] if i >= (3 if colour == 2 else 1) else 0
                raw.append((value - left) & 0xFF)
        else:
            raw.extend(line)
        previous = line

    def chunk(kind, body):
        return struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body) & 0xFFFFFFFF)

    head = struct.pack('>IIBBBBB', width, height, depth, colour, 0, 0, interlace)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', head) + chunk(b'IDAT', zlib.compress(bytes(raw)))
            + chunk(b'IEND', b''))


def grey_page(width=12, height=12):
    return [[(40, 40, 40)] * width for _ in range(height)]


def inked_page(width=12, height=12):
    rows = grey_page(width, height)
    for y in range(height):
        rows[y][y] = (200, 60, 30)
    return rows


class TheStandardLibraryReader(unittest.TestCase):
    def test_it_reads_the_size_and_the_pixels_of_a_png(self):
        data = make_png(12, 9, inked_page(12, 9))
        width, height, rows = F.png_rows(data)
        self.assertEqual((width, height), (12, 9))
        self.assertEqual(rows[0][0], (200, 60, 30))
        self.assertEqual(rows[0][1], (40, 40, 40))

    def test_it_unfilters_a_png_whose_rows_carry_a_filter(self):
        data = make_png(6, 4, inked_page(6, 4), filters=True)
        _w, _h, rows = F.png_rows(data)
        self.assertEqual(rows[0][0], (200, 60, 30))
        self.assertEqual(rows[1][1], (200, 60, 30))

    def test_a_grey_png_is_read_and_has_no_colour(self):
        data = make_png(9, 9, [[40] * 9 for _ in range(9)], colour=0)
        width, height, rows = F.png_rows(data)
        self.assertEqual((width, height), (9, 9))
        share, colours = F.sample_colour(rows)
        self.assertEqual(share, 0.0)
        self.assertEqual(colours, 1)

    def test_a_png_it_cannot_decode_is_said_not_guessed(self):
        for bad in (make_png(6, 6, inked_page(6, 6), interlace=1),      # entrelazado
                    make_png(6, 6, inked_page(6, 6), depth=16)):        # 16 bits por canal
            with self.assertRaises(ValueError):
                F.png_rows(bad)
        with self.assertRaises(ValueError):
            F.png_rows(b'not a png at all')

    def test_a_png_that_cannot_be_decoded_is_reported_as_unverified(self, ):
        original = F.png_colour_stats
        F.png_colour_stats = lambda path: (_ for _ in ()).throw(ValueError('a PNG this reader does not decode'))
        try:
            with self.assertRaises(SystemExit) as caught:
                F.check_png('/tmp/inventado.png')
        finally:
            F.png_colour_stats = original
        self.assertIn('could NOT be verified', str(caught.exception))

    def test_the_colour_is_counted_the_same_way_from_rows(self):
        share, colours = F.sample_colour(inked_page(30, 30))
        self.assertGreater(share, 0.0)
        self.assertGreaterEqual(colours, 2)


class WithoutPillow(unittest.TestCase):
    def test_the_colour_is_read_with_the_standard_library_when_pillow_is_absent(self):
        # el entorno del toolkit no tiene Pillow: la comprobacion tiene que correr igual, no saltarse en silencio
        import os, sys, tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'x.png')
            with open(path, 'wb') as fh:
                fh.write(make_png(30, 30, inked_page(30, 30)))
            saved = sys.modules.get('PIL', 'missing')
            sys.modules['PIL'] = None                       # hace que `from PIL import Image` levante ImportError
            try:
                share, colours = F.png_colour_stats(path)
            finally:
                if saved == 'missing':
                    del sys.modules['PIL']
                else:
                    sys.modules['PIL'] = saved
        self.assertGreater(share, 0.0)
        self.assertGreaterEqual(colours, 2)


class TheSize(unittest.TestCase):
    def test_the_size_comes_from_the_header(self):
        import tempfile, os
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'x.png')
            with open(path, 'wb') as fh:
                fh.write(make_png(20, 10, inked_page(20, 10)))
            self.assertEqual(F.png_size(path), (20, 10))

    def test_a_cropped_png_is_refused_against_the_svg(self):
        import tempfile, os
        with tempfile.TemporaryDirectory() as tmp:
            svg = os.path.join(tmp, 'x.svg')
            png = os.path.join(tmp, 'x.png')
            with open(svg, 'w', encoding='utf-8') as fh:
                fh.write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 50"></svg>')
            with open(png, 'wb') as fh:
                fh.write(make_png(200, 100, inked_page(200, 100)))
            F.check_size(svg, png)                                       # las mismas proporciones y no mas pequeno: pasa
            with open(png, 'wb') as fh:
                fh.write(make_png(200, 200, inked_page(200, 200)))        # recortado a un cuadrado
            with self.assertRaises(SystemExit) as caught:
                F.check_size(svg, png)
        self.assertIn('cropped or shrunk', str(caught.exception))


class WhatCannotBeRead(unittest.TestCase):
    def test_an_oserror_from_the_reader_is_unverified_not_a_traceback(self):
        # con Pillow instalado, un PNG de 16 bits o corrupto lanza OSError: tiene que salir el aviso, no el error
        original = F.png_colour_stats
        F.png_colour_stats = lambda path: (_ for _ in ()).throw(OSError('unrecognized data stream contents'))
        try:
            with self.assertRaises(SystemExit) as caught:
                F.check_png('/tmp/inventado.png')
        finally:
            F.png_colour_stats = original
        message = str(caught.exception)
        self.assertIn('could NOT be verified', message)
        self.assertIn('1, 2 or 4 bits', message)      # un PNG bueno en paleta pequena lee igual: se dice


class APngThatIsNotThere(unittest.TestCase):
    def test_a_missing_png_is_said_as_missing_not_as_unverified(self):
        # FileNotFoundError es OSError: sin esta rama el mensaje diria que el PNG se escribio y no se pudo leer
        with self.assertRaises(SystemExit) as caught:
            F.check_png('/tmp/no-existe-de-verdad.png')
        message = str(caught.exception)
        self.assertIn('is not there', message)
        self.assertNotIn('could NOT be verified', message)
