"""Lote 29: `gwt-corpus sweep --json` dice lo mismo que sus diez columnas, y sigue escribiendo el cuaderno."""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gwt_corpus as C

FIX = os.path.join(HERE, 'fixtures')
KEYS = ('key', 'label', 'match', 'phrase', 'source', 'date', 'where', 'page', 'sha256', 'snippet')


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = C.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class SweepJson(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        for sub in ('fscache', 'reader', 'books'):
            shutil.copytree(os.path.join(FIX, sub), os.path.join(self.dir, sub))
        self.db = os.path.join(self.dir, 'idx', 'corpus.db')
        roots = [os.path.join(self.dir, s) for s in ('fscache', 'reader', 'books')]
        code, _out, err = run('update', '--db', self.db, *roots)
        self.assertEqual(code, 0, err)
        self.names = os.path.join(FIX, 'persons.tsv')

    def tearDown(self):
        self.tmp.cleanup()

    def test_json_matches_the_columns(self):
        code, table, err = run('sweep', '--db', self.db, '--names', self.names, '--control', 'Ana Ibarvex Zubvex')
        self.assertEqual(code, 0, err)
        code, out, err_json = run('sweep', '--db', self.db, '--names', self.names,
                                  '--control', 'Ana Ibarvex Zubvex', '--json')
        self.assertEqual(code, 0, err_json)
        lines = table.splitlines()
        self.assertEqual(lines[0].split('\t'), list(KEYS))
        want = [dict(zip(KEYS, line.split('\t'))) for line in lines[1:]]
        self.assertTrue(want)  # the fixtures do find something, so the comparison is not empty on both sides
        self.assertEqual(json.loads(out), want)
        self.assertEqual(err, err_json)  # the summary on stderr does not change

    def test_json_still_writes_the_ledger_rows(self):
        ledger = os.path.join(self.dir, 'buscado.tsv')
        code, out, err = run('sweep', '--db', self.db, '--names', self.names, '--control', 'Ana Ibarvex Zubvex',
                             '--ledger', ledger, '--agent', 'lane-a', '--json')
        self.assertEqual(code, 0, err)
        self.assertTrue(json.loads(out))
        rows = [l.split('\t') for l in open(ledger, encoding='utf-8').read().splitlines()[1:]]
        self.assertTrue(rows)
        self.assertIn('ledger rows written', err)
