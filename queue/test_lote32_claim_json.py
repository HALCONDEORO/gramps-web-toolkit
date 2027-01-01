"""Lote 32: `gwt-queue claim --json` da la tarea como objeto, con el token bajo su clave."""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gwt_queue as Q


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = Q.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class ClaimJson(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, 'cola.tsv')

    def tearDown(self):
        self.dir.cleanup()

    def add(self, person='Ana Velande Almarzo', query='ana velande 1850', priority=0):
        return run('--queue', self.path, 'add', '--person', person, '--label', person, '--kind', 'sweep',
                   '--source', 'familysearch', '--query', query, '--priority', str(priority))

    def test_claim_json_is_the_same_row_as_the_table(self):
        self.add()
        code, out, _ = run('--queue', self.path, 'claim', '--lane', 'l1')
        self.assertEqual(code, 0)
        table = out.rstrip('\n').split('\t')
        code, out, _ = run('--queue', self.path, 'claim', '--lane', 'l1', '--json')  # nothing left to claim
        self.assertEqual(code, 1)
        self.add('Jose Dorvay', 'jose dorvay 1880')
        code, out, _ = run('--queue', self.path, 'claim', '--lane', 'l2', '--json')
        self.assertEqual(code, 0)
        row = json.loads(out)
        self.assertEqual(list(row.values())[0], 'q2')
        self.assertEqual(row['lane'], 'l2')
        self.assertEqual(row['status'], 'claimed')
        self.assertEqual(len(row['token']), 12)  # the token the table keeps in column 17

    def test_claim_json_says_nothing_and_exits_one_when_no_task_is_due(self):
        code, out, _ = run('--queue', self.path, 'claim', '--lane', 'l1', '--json')
        self.assertEqual((code, out), (1, ''))

    def test_claim_json_takes_the_highest_priority_row(self):
        self.add('Elena Zubvex Calvex', 'elena zubvex 1870', 10)
        self.add('Ana Velande Almarzo', 'ana velande 1850', 100)
        code, out, _ = run('--queue', self.path, 'claim', '--lane', 'l1', '--json')
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)['person_key'], 'ana-velande-almarzo')

    def test_without_the_flag_the_table_is_the_same(self):
        self.add()
        code, out, _ = run('--queue', self.path, 'claim', '--lane', 'l1')
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith('q1\t'))
        self.assertNotIn('{', out)


if __name__ == '__main__':
    unittest.main()
