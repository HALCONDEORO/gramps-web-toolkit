"""Lote 26: con `--json` y sin nada que contar, los dos informes dan JSON parseable y la frase por stderr."""
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

import gwt_books as B

MAP = ('parish\ttipo\tfirst_year\tlast_year\testado\torden\tref\tchecked\n'
       'Almarzo\tbautismos\t1780\t1799\tindex\t1\tlegajo 4\t2026-01-02\n')


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = B.main(argv)
    return code, out.getvalue(), err.getvalue()


class JsonEmpty(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.map = os.path.join(self.dir, 'indices.tsv')
        with open(self.map, 'w', encoding='utf-8') as f:
            f.write(MAP)
        self.log = os.path.join(self.dir, 'libros.tsv')
        with open(self.log, 'w', encoding='utf-8') as f:
            f.write('book\timage\tdate\tnote\tseen\tacts\tpriest\treader\n')
            f.write('Libro A\t1\t1793-03-12\tvista 1\t\t1\t1\tlane-a\n')

    def test_indices_without_a_match_gives_json_and_the_note_on_stderr(self):
        code, out, err = run(['indices', '--parish', 'Nadie', '--map', self.map, '--json'])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out), [])
        self.assertIn('nothing recorded for that parish', err)
        self.assertNotIn('nothing recorded', out)  # nothing but JSON on stdout

    def test_indices_without_a_match_without_json_keeps_the_plain_line(self):
        code, out, err = run(['indices', '--parish', 'Nadie', '--map', self.map])
        self.assertEqual(code, 1)
        self.assertIn('nothing recorded for that parish', out)
        self.assertEqual(err, '')

    def test_refs_without_findings_already_gives_json(self):
        # the other report of the package that has --json: it already answered [] and needed no change
        code, out, err = run(['refs', '--log', self.log, '--json'])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), [])

    def test_refs_without_findings_without_json_keeps_the_plain_line(self):
        code, out, err = run(['refs', '--log', self.log])
        self.assertEqual(code, 0)
        self.assertIn('no reference is shared', out)
        self.assertEqual(err, '')
