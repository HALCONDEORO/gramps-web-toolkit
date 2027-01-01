"""Lote 34: `coverage convert --dry-run` y `doubts resolve --dry-run` dicen lo que harian y no escriben nada."""
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gwt_coverage as C
import gwt_doubts as D

OLD_COLUMNS = 'date\tagent\tbranch\tbook\tark\timages\tyears\tplace\tresult\tnote\n'
ROW = ('1794-05-02\tcarril-uno\tFota\tLibro de prueba 1790-1800\t3:1:AAAA-BBBB\t69\t1794\tPueblo\t'
       'hallazgo\tuna nota\n')


def run(module, *argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = module.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class CoverageConvertDryRun(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.src = os.path.join(self.dir.name, 'viejo.tsv')
        self.dst = os.path.join(self.dir.name, 'nuevo.tsv')
        with open(self.src, 'w', encoding='utf-8') as fh:
            fh.write(OLD_COLUMNS + ROW)

    def tearDown(self):
        self.dir.cleanup()

    def test_dry_run_counts_the_rows_and_writes_nothing(self):
        code, out, _ = run(C, 'convert', '--from-file', self.src, '--to-file', self.dst, '--dry-run')
        self.assertEqual(code, 0)
        self.assertIn('1 row(s) would be written', out)
        self.assertIn('nothing written', out)
        self.assertFalse(os.path.exists(self.dst))  # no file, not even an empty one

    def test_the_dry_run_counts_exactly_what_the_real_run_writes(self):
        run(C, 'convert', '--from-file', self.src, '--to-file', self.dst)  # the row is in the target now
        code, out, _ = run(C, 'convert', '--from-file', self.src, '--to-file', self.dst, '--dry-run')
        self.assertEqual(code, 0)
        self.assertIn('0 row(s) would be written', out)  # the same rule as the real run: an exact repeat is skipped
        before = open(self.dst, encoding='utf-8').read()
        code, out, _ = run(C, 'convert', '--from-file', self.src, '--to-file', self.dst)
        self.assertEqual(code, 0)
        self.assertIn('0 rows written', out)
        self.assertEqual(open(self.dst, encoding='utf-8').read(), before)  # the sheet did not grow

    def test_the_real_run_still_writes_the_rows(self):
        code, out, _ = run(C, 'convert', '--from-file', self.src, '--to-file', self.dst)
        self.assertEqual(code, 0)
        self.assertIn('1 rows written', out)
        self.assertTrue(os.path.exists(self.dst))


class DoubtsResolveDryRun(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.rows = os.path.join(self.dir.name, 'actas.tsv')
        self.out = os.path.join(self.dir.name, 'resueltas.tsv')
        self.fixes = os.path.join(self.dir.name, 'arreglos.tsv')
        with open(self.rows, 'w', encoding='utf-8') as fh:
            fh.write('vista\tfecha\ttexto\tnota\n')
            fh.write('0042\t12 mars 1793\tbautice a Maria alh_ja zorvalo hija de alh_ja luis\tuna nota\n')
        with open(self.fixes, 'w', encoding='utf-8') as fh:
            fh.write('vista\tpalabra\tcorreccion\n')
            fh.write('0042\talh_ja\talhaja\n')

    def tearDown(self):
        self.dir.cleanup()

    def test_dry_run_says_what_it_would_write_and_writes_nothing(self):
        code, out, _ = run(D, 'resolve', '--rows', self.rows, '--fixes', self.fixes, '--out', self.out, '--dry-run')
        self.assertEqual(code, 0)
        self.assertIn('would write 1 row(s)', out)
        self.assertIn('1 correction(s)', out)
        self.assertIn('nothing written', out)
        self.assertFalse(os.path.exists(self.out))

    def test_dry_run_still_refuses_a_correction_that_matches_nothing(self):
        bad = os.path.join(self.dir.name, 'malos.tsv')
        with open(bad, 'w', encoding='utf-8') as fh:
            fh.write('vista\tpalabra\tcorreccion\n')
            fh.write('0042\tnada\talgo\n')
        code, out, err = run(D, 'resolve', '--rows', self.rows, '--fixes', bad, '--out', self.out, '--dry-run')
        self.assertEqual(code, 2)  # the same refusal the real run gives, not a happy "would write"
        self.assertIn('no marked word matches', err)
        self.assertFalse(os.path.exists(self.out))

    def test_the_real_run_still_writes_the_sheet(self):
        code, _, _ = run(D, 'resolve', '--rows', self.rows, '--fixes', self.fixes, '--out', self.out)
        self.assertEqual(code, 0)
        self.assertTrue(os.path.exists(self.out))


if __name__ == '__main__':
    unittest.main()
