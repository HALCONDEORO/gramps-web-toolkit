"""Lote 26: `gwt-doubts resolve --json` dice lo mismo que su tabla, y la hoja corregida se escribe igual."""
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

import gwt_doubts as D


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = D.main(argv)
    return code, out.getvalue(), err.getvalue()


class ResolveJson(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.rows = os.path.join(self.dir, 'acts.tsv')
        self.fixes = os.path.join(self.dir, 'fixes.tsv')
        with open(self.rows, 'w', encoding='utf-8') as f:
            f.write('vista\tfecha\ttexto\tnota\n')
            f.write('0042\t12 mars 1793\tbautice a Maria alh_ja zorvalo hija de alh_ja luis\tuna nota\n')
            f.write('0043\t1 avril 1793\tsepultura de Pedro Garci_ anciano\t\n')
        with open(self.fixes, 'w', encoding='utf-8') as f:
            f.write('vista\tpalabra\tcorreccion\n')
            f.write('0042\talh_ja\talhaja\n')
            f.write('0043\tGarci_\tGarci\n')

    def test_resolve_json_matches_the_table(self):
        table_out = os.path.join(self.dir, 'tabla.tsv')
        argv = ['resolve', '--rows', self.rows, '--fixes', self.fixes, '--out', table_out]
        code, table, _ = run(argv)
        self.assertEqual(code, 0)
        json_out = os.path.join(self.dir, 'json.tsv')
        code, out, _ = run(['resolve', '--rows', self.rows, '--fixes', self.fixes, '--out', json_out, '--json'])
        self.assertEqual(code, 0)
        lines = table.strip().splitlines()
        self.assertEqual(lines[0].split('\t'), ['image', 'word', 'correction', 'occurrences'])
        want = [dict(zip(['image', 'word', 'correction', 'occurrences'], line.split('\t'))) for line in lines[1:]]
        self.assertEqual([r['word'] for r in want], ['alh_ja', 'Garci_'])  # both corrections, in order
        self.assertEqual(json.loads(out), [{'image': '0042', 'word': 'alh_ja', 'correction': 'alhaja',
                                            'occurrences': 2},
                                           {'image': '0043', 'word': 'Garci_', 'correction': 'Garci',
                                            'occurrences': 1}])
        self.assertEqual(open(table_out, encoding='utf-8').read(), open(json_out, encoding='utf-8').read())
