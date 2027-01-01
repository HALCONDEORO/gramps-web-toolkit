"""Lote 29: `gwt-books relevo --all --json` da el resumen como objetos, sin las fichas de cada libro."""
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

import gwt_books as B


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = B.main(argv)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class RelevoJson(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.log = os.path.join(self.dir, 'libros.tsv')
        with open(self.log, 'w', encoding='utf-8') as f:
            f.write('book\timage\tdate\tnote\tseen\tacts\tpriest\treader\n')
            f.write('Libro A\t1\t1793-03-12\tvista 1\t\thallazgo\t1\tlane-a\n')
            f.write('Libro A\t2\t1793-04-01\tvista 2\t\t\t\tlane-a\n')
            f.write('Libro B\t1\t1800-01-05\tvista 1\t\thallazgo\t\tlane-b\n')

    def test_json_summary_matches_the_table(self):
        argv = ['relevo', '--log', self.log, '--all']
        code, table, err = run(argv)
        self.assertEqual(code, 0, err)
        code, out, err_json = run(argv + ['--json'])
        self.assertEqual(code, 0, err_json)
        lines = [l for l in table.splitlines() if l and not l.startswith('#')]
        self.assertEqual(lines[0].split('\t'), ['libro', 'vistas', 'ultima_vista', 'ultima_fecha', 'siguiente', 'buscado'])
        rows = [line.split('\t') for line in lines[1:] if line.split('\t')[0] in ('Libro A', 'Libro B')]
        got = json.loads(out)
        self.assertEqual([r['book'] for r in got], [row[0] for row in rows])
        self.assertEqual([r['views'] for r in got], [int(row[1]) for row in rows])
        self.assertEqual(got[0]['last_view'], None if rows[0][2] == '-' else int(rows[0][2]))

    def test_json_leaves_the_pages_out(self):
        _code, table, _ = run(['relevo', '--log', self.log, '--all'])
        _code, out, _ = run(['relevo', '--log', self.log, '--all', '--json'])
        self.assertNotIn('Relevo', out)          # no header line
        self.assertEqual(json.loads(out)[0]['book'], 'Libro A')
        self.assertIn('Libro A', table)

    def test_json_without_all_keeps_the_page(self):
        code, out, _ = run(['relevo', '--log', self.log, '--book', 'Libro A', '--json'])
        self.assertEqual(code, 0)
        self.assertIn('Libro A', out)            # one book: the page is the answer, JSON does not apply
