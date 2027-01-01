import io
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

from test_gwt_ad41 import MANIFEST, Reply, a, cli, jpeg, payload
import gwt_film


class FilmLog(unittest.TestCase):
    def test_the_command_help_says_log_goes_either_side(self):
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(SystemExit):
            gwt_film.main(['locate', '--help'])
        self.assertIn('accepted here or before the command', ' '.join(out.getvalue().split()))


class Halves(unittest.TestCase):
    def test_two_pages_cover_the_view_and_fit_one_request(self):
        for w, h in ((2700, 1900), (3000, 8000), (9001, 7003), (30000, 30000)):
            boxes = a.halves((w, h))
            for x, side in ((0, 'left'), (w // 2, 'right')):
                got = [tuple(map(int, box.split(','))) for box in boxes[side]]
                self.assertEqual(got[0][:2], (x, 0))
                self.assertEqual(sum(g[3] for g in got), h)
                self.assertTrue(all(g[2] * g[3] <= a.PIXEL_LIMIT for g in got))
                self.assertEqual(got[0][2], w // 2 if side == 'left' else w - w // 2)

    def test_a_measured_size_moves_the_boxes_and_says_so(self):
        # el manifest da 2700x1900; el lector mide 3070x2200 en la imagen que se ha bajado
        code, out, err, calls, _ = cli(['halves', MANIFEST, '--vista', '1', '--tamano', '3070x2200'], [payload()])
        self.assertEqual(code, 0, err)
        self.assertEqual(out['recortes'], {'left': ['0,0,1535,2200'], 'right': ['1535,0,1535,2200']})
        self.assertIn('the manifest gives 2700x1900 and --tamano says 3070x2200', err)

    def test_the_json_of_halves_says_the_size_the_boxes_were_worked_out_on(self):
        code, out, err, _, _ = cli(['halves', MANIFEST, '--vista', '1', '--tamano', '3070x2200'], [payload()])
        self.assertEqual(code, 0, err)
        self.assertEqual(out['dimensiones_usadas'], [3070, 2200])      # lo que se uso, no lo que dice el manifest
        self.assertEqual(out['dimensiones_imagen'], [2700, 1900])      # el manifest sigue diciendo lo suyo

    def test_halves_without_tamano_has_no_dimensiones_usadas(self):
        code, out, err, _, _ = cli(['halves', MANIFEST, '--vista', '1'], [payload()])
        self.assertEqual(code, 0, err)
        self.assertNotIn('dimensiones_usadas', out)

    def test_a_measured_size_that_matches_the_manifest_says_nothing(self):
        code, out, err, _, _ = cli(['halves', MANIFEST, '--vista', '1', '--tamano', '2700x1900'], [payload()])
        self.assertEqual(code, 0, err)
        self.assertEqual(out['recortes'], {'left': ['0,0,1350,1900'], 'right': ['1350,0,1350,1900']})
        self.assertNotIn('warning', err)

    def test_a_measured_size_that_is_not_a_size_is_refused(self):
        for bad in ('3070', '3070x', 'x2200', 'abcx2200', '0x2200', '3070x30001'):
            code, _, err, _, _ = cli(['halves', MANIFEST, '--vista', '1', '--tamano', bad], [payload()])
            self.assertEqual(code, 2, bad)
            self.assertIn('WIDTHxHEIGHT', err)

    def test_the_boxes_of_a_measured_size_are_accepted_by_the_crop_that_follows(self):
        # el caso que motiva la bandera: el manifest dice 2700x1900 y la imagen medida es 3070x2200.
        # Las cajas de halves --tamano se piden con image --recorte --tamano, de punta a punta.
        box = '1535,0,1535,2200'
        expected = a.HOST + '/iiif/FAKE_REGISTER/SYNTHETIC_0001.JPG/' + box + '/full/0/default.jpg'
        body = jpeg(1535, 2200)
        with TemporaryDirectory() as root:
            path = Path(root) / 'synthetic-medida.jpg'
            argv = ['image', MANIFEST, '--vista', '1', '--salida', str(path), '--recorte', box,
                    '--tamano', '3070x2200']
            code, out, err, calls, _ = cli(argv, [payload(), Reply(body, expected, 'image/jpeg')])
            self.assertEqual(code, 0, err)
            self.assertEqual(calls[1].full_url, expected)
            self.assertEqual(path.read_bytes(), body)

    def test_the_same_crop_without_the_measured_size_is_refused(self):
        # sin --tamano el recorte medido no cabe en el tamano del manifest, y se dice
        with TemporaryDirectory() as root:
            path = Path(root) / 'synthetic-sin-medida.jpg'
            argv = ['image', MANIFEST, '--vista', '1', '--salida', str(path), '--recorte', '1535,0,1535,2200']
            code, out, err, calls, _ = cli(argv, [payload()])
            self.assertEqual(code, 2)
            self.assertIn('crop outside the image', err)
            self.assertEqual(len(calls), 1)          # no llego a pedir la imagen

    def test_the_command_downloads_no_image(self):
        code, out, err, calls, _ = cli(['halves', MANIFEST, '--vista', '1'], [payload()])
        self.assertEqual(code, 0, err)
        self.assertEqual(len(calls), 1)
        self.assertEqual(out['recortes'], {'left': ['0,0,1350,1900'], 'right': ['1350,0,1350,1900']})


if __name__ == '__main__':
    unittest.main()
