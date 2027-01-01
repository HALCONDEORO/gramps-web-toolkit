"""Lote 25: `gwt-books indices --json` dice lo mismo que su tabla, fila a fila."""
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

import gwt_books as B

MAP = ('parish\ttipo\tfirst_year\tlast_year\testado\torden\tref\tchecked\n'
       'Almarzo\tbautismos\t1780\t1799\tindex\t1\tlegajo 4\t2026-01-02\n'
       'Almarzo\tentierros\t1800\t1815\tno-index\t\t\t\n'
       'Otro lugar\tbautismos\t1700\t1750\tindex\t2\t\t\n')


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = B.main(argv)
    return code, out.getvalue(), err.getvalue()


class IndicesJson(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.map = os.path.join(self.dir, 'indices.tsv')
        with open(self.map, 'w', encoding='utf-8') as f:
            f.write(MAP)

    def test_indices_json_matches_the_table(self):
        argv = ['indices', '--parish', 'Almarzo', '--map', self.map]
        code, table, _ = run(argv)
        self.assertEqual(code, 0)
        code, out, _ = run(argv + ['--json'])
        self.assertEqual(code, 0)
        lines = table.splitlines()  # no strip: the empty trailing columns are real columns
        self.assertEqual(lines[0].split('\t'), list(B.INDEX_COLUMNS))
        want = [dict(zip(B.INDEX_COLUMNS, line.split('\t'))) for line in lines[1:]]
        self.assertEqual([r['tipo'] for r in want], ['bautismos', 'entierros'])
        self.assertEqual(json.loads(out), want)

    def test_indices_json_keeps_the_empty_cells_empty(self):
        _code, out, _ = run(['indices', '--parish', 'Almarzo', '--json', '--map', self.map])
        got = json.loads(out)
        self.assertEqual(got[1]['ref'], '')
        self.assertEqual(got[1]['estado'], 'no-index')

    def test_indices_json_without_a_match_is_still_json(self):
        code, out, err = run(['indices', '--parish', 'Nadie', '--map', self.map, '--json'])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out), [])  # a caller that asked for JSON can always parse the answer
        self.assertIn('nothing recorded for that parish', err)  # the note moves to stderr, not lost
