"""Lote 25: `gwt-coverage seen --json` dice lo mismo que su tabla, fila a fila."""
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

import gwt_coverage as C

ROW = dict(agent='a1', branch='Fota', book='Sample baptisms 1790-1800', ark='3:1:AAAA-BBBB', images='69',
           years='1794', place='Sample', result='hallazgo', note='')


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = C.main(argv)
    return code, out.getvalue(), err.getvalue()


class CoverageJson(unittest.TestCase):
    def setUp(self):
        self.f = tempfile.mktemp(suffix='.tsv')
        C.add(self.f, ROW)
        C.add(self.f, dict(ROW, images='70', result='vacio'))

    def tearDown(self):
        if os.path.exists(self.f):
            os.remove(self.f)

    def test_seen_json_matches_the_table(self):
        argv = ['seen', '--file', self.f, '--book', 'sample', '--images', '65-75']
        code, table, _ = run(argv)
        self.assertEqual(code, 0)
        code, out, _ = run(argv + ['--json'])
        self.assertEqual(code, 0)
        lines = table.splitlines()  # no strip: served_px is a real, usually empty, column
        want = [dict(zip(C.COLS, line.split('\t'))) for line in lines]
        self.assertEqual(len(want), 2)
        self.assertEqual(json.loads(out), want)

    def test_seen_json_is_empty_and_exits_1_when_nothing_matches(self):
        code, out, _ = run(['seen', '--file', self.f, '--book', 'nope', '--json'])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out), [])
