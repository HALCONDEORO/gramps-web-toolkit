"""Lote 33: `gwt-queue add --json` da cada tarea escrita como objeto, en el mismo formato que lee --jsonl."""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gwt_queue as Q


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = Q.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class AddJson(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, 'cola.tsv')

    def tearDown(self):
        self.dir.cleanup()

    def test_add_json_is_the_same_row_as_the_table(self):
        code, out, _ = run('--queue', self.path, 'add', '--person', 'Ana Velande Almarzo',
                           '--label', 'Ana Velande Almarzo', '--kind', 'sweep', '--source', 'familysearch',
                           '--query', 'ana velande 1850', '--priority', '100')
        self.assertEqual(code, 0)
        table = out.rstrip('\n').split('\t')
        code, out, _ = run('--queue', self.path, 'add', '--person', 'Jose Dorvay', '--label', 'Jose Dorvay',
                           '--kind', 'sweep', '--source', 'familysearch', '--query', 'jose dorvay 1880',
                           '--priority', '10', '--json')
        self.assertEqual(code, 0)
        row = json.loads(out)
        self.assertEqual(tuple(row), Q.COLUMNS)
        self.assertEqual(row['id'], 'q2')
        self.assertEqual(row['person_key'], 'jose-dorvay')
        self.assertEqual(len(out.rstrip('\n').splitlines()), 1)  # one object per line, as --jsonl reads it

    def test_the_row_add_json_prints_goes_back_in_through_jsonl(self):
        code, out, _ = run('--queue', self.path, 'add', '--person', 'Ana Velande Almarzo',
                           '--label', 'Ana Velande Almarzo', '--kind', 'sweep', '--source', 'familysearch',
                           '--query', 'ana velande 1850', '--priority', '100', '--json')
        self.assertEqual(code, 0)
        other = os.path.join(self.dir.name, 'otra.tsv')
        with mock.patch('sys.stdin', io.StringIO(out)):  # the line add printed, straight back in
            code, again, err = run('--queue', other, 'add', '--jsonl', '-', '--json')
        self.assertEqual(code, 0, err)
        first, second = json.loads(out), json.loads(again)
        for field in ('person_key', 'person_label', 'kind', 'source', 'query', 'priority'):
            self.assertEqual(second[field], first[field])
        self.assertEqual(second['id'], 'q1')  # a new queue, so the same first id

    def test_add_json_writes_one_line_per_task_of_a_jsonl_batch(self):
        batch = os.path.join(self.dir.name, 'lote.jsonl')
        with open(batch, 'w', encoding='utf-8') as fh:
            for i in range(2):
                fh.write(json.dumps({'person': 'Persona Ficticia %d' % i, 'kind': 'sweep',
                                     'source': 'familysearch', 'query': 'persona ficticia %d 1850' % i}) + '\n')
        code, out, err = run('--queue', self.path, 'add', '--jsonl', batch, '--json')
        self.assertEqual(code, 0, err)
        rows = [json.loads(line) for line in out.splitlines()]
        self.assertEqual([r['id'] for r in rows], ['q1', 'q2'])
        self.assertEqual([r['person_key'] for r in rows], ['persona-ficticia-0', 'persona-ficticia-1'])

    def test_add_json_with_dedupe_answers_the_row_that_already_stands_for_the_task(self):
        run('--queue', self.path, 'add', '--person', 'Ana Velande Almarzo', '--query', 'ana velande 1850')
        code, out, _ = run('--queue', self.path, 'add', '--person', 'Ana Velande Almarzo',
                           '--query', 'ana velande 1850', '--dedupe', '--json')
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)['id'], 'q1')  # the row that was already there, not a second one
        self.assertEqual(len(open(self.path, encoding='utf-8').read().splitlines()), 2)  # header and one row

    def test_without_the_flag_the_row_is_the_table(self):
        code, out, _ = run('--queue', self.path, 'add', '--person', 'Ana Velande Almarzo',
                           '--query', 'ana velande 1850')
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith('q1\t'))
        self.assertNotIn('{', out)


if __name__ == '__main__':
    unittest.main()
