"""Lote 35: `gwt-catalogue drafts --dry-run` dice lo que escribiria, fichero a fichero, y no escribe nada."""
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gwt_catalogue as C

TODAY = '2027-01-01'
# ts, kind, book, declared, seen, images, url: the seven fields the toolkit writes
NOTE = '\t'.join(['2026-12-30T10:00:00+00:00', 'span', 'demo-greffe-120/1', '1743-1746', '1743-1750',
                 '44,52', 'https://example.invalid/ficha/120-1']) + '\n'


class CatalogueDryRun(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.state = os.path.join(self.dir.name, 'estado')
        self.out = os.path.join(self.dir.name, 'borradores')
        os.makedirs(self.state)
        with open(os.path.join(self.state, 'catalogue.tsv'), 'w', encoding='utf-8') as fh:
            fh.write(NOTE)

    def tearDown(self):
        self.dir.cleanup()

    def run_drafts(self, *argv):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = C.main(['drafts', '--state-dir', self.state, '--out', self.out, '--today', TODAY, *argv])
        return code, out.getvalue(), err.getvalue()

    def test_dry_run_names_the_files_and_writes_none_of_them(self):
        code, out, err = self.run_drafts('--dry-run')
        self.assertEqual(code, 0)
        self.assertIn('demo-greffe-120/1\t1743-1746 -> 1743-1750', out)  # the same table it always prints
        self.assertIn('1 correcciones, 0 sin aviso', out)
        self.assertIn('dry run, 2 draft(s) not written', err)  # and it says how many it did not write
        self.assertFalse(os.path.exists(self.out))           # not even the folder

    def test_dry_run_json_lists_the_files_it_would_write(self):
        code, out, err = self.run_drafts('--dry-run', '--json')
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(len(payload['proposals']), 1)
        self.assertEqual([os.path.basename(p) for p in payload['written']],
                         ['atlas-fuentes-propuesta.json', 'aviso-demo-greffe-120-1.md'])
        self.assertFalse(os.path.exists(self.out))

    def test_the_real_run_still_writes_them(self):
        code, out, err = self.run_drafts()
        self.assertEqual(code, 0)
        self.assertNotIn('dry run', err)
        self.assertTrue(os.path.exists(os.path.join(self.out, 'atlas-fuentes-propuesta.json')))
        self.assertTrue(os.path.exists(os.path.join(self.out, 'aviso-demo-greffe-120-1.md')))


if __name__ == '__main__':
    unittest.main()
