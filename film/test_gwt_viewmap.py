import io, os, tempfile, unittest
from contextlib import redirect_stderr, redirect_stdout
from gwt_viewmap import main, direction, contradictions

SHEET = ('libro\tseccion\tvue\tano\n'
         'LIBRO-INVENTADO\tbautismos\t21\t1646\n'
         'LIBRO-INVENTADO\tbautismos\t81\t1650\n'
         'LIBRO-INVENTADO\tbautismos\t161\t1655\n'
         'LIBRO-INVENTADO\tbautismos\t261\t1663\n'
         'LIBRO-INVENTADO\tmatrimonios\t285\t1663\n'
         'LIBRO-INVENTADO\tmatrimonios\t303\t1658\n'
         'LIBRO-INVENTADO\tmatrimonios\t316\t1656\n'
         'LIBRO-INVENTADO\tmatrimonios\t321\t1655\n'
         'LIBRO-INVENTADO\tmatrimonios\t100\t1655?\n'
         'OTRO-LIBRO\tentierros\t5\t1700\n')

def run(argv):
    out = io.StringIO()
    with redirect_stderr(io.StringIO()), redirect_stdout(out):
        code = main(argv)
    return code, out.getvalue()

class Viewmap(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix='.tsv', delete=False, mode='w')
        self.tmp.write(SHEET)
        self.tmp.close()
    def tearDown(self):
        os.unlink(self.tmp.name)

    def test_mapa_directions(self):
        code, out = run(['mapa', '--lecturas', self.tmp.name])
        self.assertEqual(code, 0)
        self.assertIn('LIBRO-INVENTADO\tbautismos\tdirecto\t4 anclas', out)
        self.assertIn('LIBRO-INVENTADO\tmatrimonios\tinverso\t4 anclas', out)
        self.assertIn('OTRO-LIBRO\tentierros\tsin direccion\t1 anclas', out)
    def test_doubtful_is_no_anchor(self):
        code, out = run(['mapa', '--lecturas', self.tmp.name])
        self.assertNotIn('v100=', out)
    def test_contradiction_listed(self):
        with open(self.tmp.name, 'a') as fh:
            fh.write('LIBRO-INVENTADO\tbautismos\t100\t1700\n')
        code, out = run(['mapa', '--lecturas', self.tmp.name])
        self.assertIn('CONTRADICCION vue 100 ano 1700', out)
    def test_full_date_gives_its_year(self):
        with open(self.tmp.name, 'a') as fh:
            fh.write('LIBRO-INVENTADO\tentierros\t10\t1670-03-01\n')
            fh.write('LIBRO-INVENTADO\tentierros\t20\t1672\n')
        code, out = run(['mapa', '--lecturas', self.tmp.name])
        self.assertEqual(code, 0)
        self.assertIn('LIBRO-INVENTADO\tentierros\tdirecto\t2 anclas\tv10=1670 v20=1672', out)
    def test_contradiction_in_inverse_section(self):
        with open(self.tmp.name, 'a') as fh:
            fh.write('LIBRO-INVENTADO\tmatrimonios\t400\t1700\n')
        code, out = run(['mapa', '--lecturas', self.tmp.name])
        self.assertIn('CONTRADICCION vue 400 ano 1700', out)
    def test_siguiente_direct_section(self):
        code, out = run(['siguiente', '--lecturas', self.tmp.name, '--libro', 'LIBRO-INVENTADO',
                         '--seccion', 'bautismos', '--ano', '1652'])
        self.assertEqual((code, out.strip()), (0, '121'))
    def test_siguiente_inverse_section(self):
        code, out = run(['siguiente', '--lecturas', self.tmp.name, '--libro', 'LIBRO-INVENTADO',
                         '--seccion', 'matrimonios', '--ano', '1657'])
        self.assertEqual((code, out.strip()), (0, '309'))
    def test_siguiente_exact_anchor(self):
        code, out = run(['siguiente', '--lecturas', self.tmp.name, '--libro', 'LIBRO-INVENTADO',
                         '--seccion', 'bautismos', '--ano', '1655'])
        self.assertEqual((code, out.strip()), (0, '161'))
    def test_siguiente_before_all(self):
        code, out = run(['siguiente', '--lecturas', self.tmp.name, '--libro', 'LIBRO-INVENTADO',
                         '--seccion', 'bautismos', '--ano', '1600'])
        self.assertEqual((code, out.strip()), (0, '21'))
    def test_siguiente_after_all(self):
        code, out = run(['siguiente', '--lecturas', self.tmp.name, '--libro', 'LIBRO-INVENTADO',
                         '--seccion', 'bautismos', '--ano', '1700'])
        self.assertEqual((code, out.strip()), (0, '261'))
    def test_siguiente_gap_of_one(self):
        with open(self.tmp.name, 'a') as fh:
            fh.write('LIBRO-INVENTADO\tbautismos\t82\t1652\n')
        code, _ = run(['siguiente', '--lecturas', self.tmp.name, '--libro', 'LIBRO-INVENTADO',
                       '--seccion', 'bautismos', '--ano', '1651'])
        self.assertEqual(code, 1)
    def test_siguiente_unknown_book(self):
        code, _ = run(['siguiente', '--lecturas', self.tmp.name, '--libro', 'NO-HAY',
                       '--seccion', 'bautismos', '--ano', '1655'])
        self.assertEqual(code, 1)
    def test_siguiente_no_direction(self):
        code, out = run(['siguiente', '--lecturas', self.tmp.name, '--libro', 'OTRO-LIBRO',
                         '--seccion', 'entierros', '--ano', '1700'])
        self.assertEqual((code, out.strip()), (0, '5'))
    def test_alta_appends_with_header(self):
        path = self.tmp.name + '.nuevo'
        try:
            code, _ = run(['alta', '--lecturas', path, '--libro', 'L', '--seccion', 'bautismos',
                           '--vue', '10', '--ano', '1650'])
            self.assertEqual(code, 0)
            code, _ = run(['alta', '--lecturas', path, '--libro', 'L', '--seccion', 'matrimonios',
                           '--vue', '20', '--ano', '1651', '--dudosa'])
            text = open(path).read()
            self.assertTrue(text.startswith('libro\tseccion\tvue\tano\n'))
            self.assertIn('L\tbautismos\t10\t1650\n', text)
            self.assertIn('L\tmatrimonios\t20\t1651?\n', text)
        finally:
            os.unlink(path)
    def test_alta_bad_section(self):
        code, _ = run(['alta', '--lecturas', self.tmp.name, '--libro', 'L', '--seccion', 'confirmaciones',
                       '--vue', '10', '--ano', '1650'])
        self.assertEqual(code, 2)
    def test_bad_rows_refused(self):
        with open(self.tmp.name, 'a') as fh:
            fh.write('L\tbautismos\txyz\t1650\n')
        code, _ = run(['mapa', '--lecturas', self.tmp.name])
        self.assertEqual(code, 2)
    def test_missing_file(self):
        code, _ = run(['mapa', '--lecturas', self.tmp.name + '.noexiste'])
        self.assertEqual(code, 2)
    def test_direction_helpers(self):
        self.assertEqual(direction([(1, 1600), (10, 1650)]), 'directo')
        self.assertEqual(direction([(10, 1650), (1, 1600)]), 'inverso')
        self.assertIsNone(direction([(1, 1650), (2, 1650)]))
        self.assertEqual(contradictions([(1, 1600), (10, 1500)], 'directo'), [(10, 1500)])

if __name__ == '__main__':
    unittest.main()
