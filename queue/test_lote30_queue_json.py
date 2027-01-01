"""Lote 30: la cola contesta en JSON (`list`, `report`, `stats`, `next`) y la tabla sigue igual sin la bandera."""
import datetime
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


def later(hours=2):
    return (datetime.datetime.now(datetime.timezone.utc)
            + datetime.timedelta(hours=hours)).strftime('%Y-%m-%dT%H:%M:%SZ')


class QueueJson(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, 'cola.tsv')

    def tearDown(self):
        self.dir.cleanup()

    def add(self, person='Ana Velande Almarzo', query='ana velande 1850', priority=0, *extra):
        return run('--queue', self.path, 'add', '--person', person, '--label', person, '--kind', 'sweep',
                   '--source', 'familysearch', '--query', query, '--priority', str(priority), *extra)

    def test_list_json_is_the_same_rows_as_the_table(self):
        self.add()
        self.add('Jose Dorvay', 'jose dorvay 1880')
        code, out, _ = run('--queue', self.path, 'list')
        self.assertEqual(code, 0)
        table = [line.split('\t') for line in out.splitlines()]
        code, out, _ = run('--queue', self.path, 'list', '--json')
        self.assertEqual(code, 0)
        rows = json.loads(out)
        self.assertEqual([list(row.values()) for row in rows], table)  # same columns, same values, same order
        self.assertEqual(tuple(rows[0]), Q.COLUMNS)

    def test_list_json_keeps_the_filters(self):
        self.add()
        self.add('Jose Dorvay', 'jose dorvay 1880')
        run('--queue', self.path, 'claim', '--lane', 'l1')
        code, out, _ = run('--queue', self.path, 'list', '--json', '--status', 'open')
        self.assertEqual(code, 0)
        self.assertEqual([row['id'] for row in json.loads(out)], ['q2'])
        code, out, _ = run('--queue', self.path, 'list', '--json', '--person', 'josé dorvay')
        self.assertEqual([row['person_key'] for row in json.loads(out)], ['jose-dorvay'])
        code, out, _ = run('--queue', self.path, 'list', '--json', '--lane', 'l1')
        self.assertEqual([row['id'] for row in json.loads(out)], ['q1'])

    def test_report_json_counts_and_shows_the_due_rows(self):
        for i in range(3):
            self.add('Persona Ficticia %d' % i, 'persona ficticia %d 1850' % i)
        code, out, _ = run('--queue', self.path, 'report', '--limit', '2', '--json')
        self.assertEqual(code, 0)
        answer = json.loads(out)
        self.assertEqual((answer['due'], answer['more_due'], answer['waiting'], answer['failed']), (3, 1, 0, 0))
        self.assertEqual([row['id'] for row in answer['shown']], ['q1', 'q2'])

    def test_report_json_counts_the_waiting_and_the_failed(self):
        self.add()
        self.add('Jose Dorvay', 'jose dorvay 1880', 0, '--next-at', later())
        self.add('Elena Zubvex Calvex', 'elena zubvex 1870')
        code, out, _ = run('--queue', self.path, 'claim', '--lane', 'l1', '--kind', 'sweep', '--source', 'familysearch')
        self.assertEqual(code, 0)
        code, out, _ = run('--queue', self.path, 'report', '--json')
        answer = json.loads(out)
        self.assertEqual(answer['waiting'], 1)  # the row due in two hours
        self.assertEqual(answer['failed'], 0)

    def test_next_json_says_now_when_a_task_is_due(self):
        self.add()
        code, out, _ = run('--queue', self.path, 'next', '--json')
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {'state': 'now', 'due': 1, 'at': None, 'seconds': None})

    def test_next_json_says_empty_without_a_row(self):
        code, out, _ = run('--queue', self.path, 'next', '--json')
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {'state': 'empty', 'due': 0, 'at': None, 'seconds': None})

    def test_next_json_says_how_long_to_wait(self):
        when = later()
        self.add('Jose Dorvay', 'jose dorvay 1880', 0, '--next-at', when)
        code, out, _ = run('--queue', self.path, 'next', '--json')
        self.assertEqual(code, 0)
        answer = json.loads(out)
        self.assertEqual((answer['state'], answer['due'], answer['at']), ('wait', 0, when))
        self.assertGreater(answer['seconds'], 7000)  # two hours, less the moment this takes

    def test_stats_json_counts_by_column(self):
        self.add()
        self.add('Jose Dorvay', 'jose dorvay 1880')
        run('--queue', self.path, 'claim', '--lane', 'l1')
        code, out, _ = run('--queue', self.path, 'stats', '--json')
        self.assertEqual(code, 0)
        answer = json.loads(out)
        self.assertEqual(answer['rows'], 2)
        self.assertEqual(answer['counts']['status'], {'open': 1, 'claimed': 1})
        self.assertEqual(answer['counts']['kind'], {'sweep': 2})
        self.assertEqual(answer['counts']['lane'], {'-': 1, 'l1': 1})

    def test_without_the_flag_the_table_is_the_same(self):
        self.add()
        code, out, _ = run('--queue', self.path, 'list')
        self.assertEqual(out.splitlines()[0].split('\t')[0], 'q1')
        code, out, _ = run('--queue', self.path, 'stats')
        self.assertEqual(out.splitlines()[0], 'rows\t1')
        code, out, _ = run('--queue', self.path, 'report')
        self.assertEqual(out.splitlines()[0], 'due\t1\t(claimable now)')
        code, out, _ = run('--queue', self.path, 'next')
        self.assertEqual(out.splitlines()[0], 'now\t1\t-\t-')


if __name__ == '__main__':
    unittest.main()
