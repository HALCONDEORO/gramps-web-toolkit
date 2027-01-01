"""`--json` on the three ledger reports that only knew how to print a table: list, due and stats.

The JSON says the same thing the table says, cell for cell, so a caller can read it without splitting tabs.
"""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gwt_ledger as L


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = L.main(list(argv))
        except SystemExit as exc:  # a usage refusal
            code = exc.code
    return code, out.getvalue(), err.getvalue()


DIARIO = ('person_key\tperson_label\tsource\tquery\tdate\tresult\tevidence\tagent\tnext_date\tcontrol\n'
          'P1\tAna Zorvalo\tbeniel-bautismos-1793-1798\tAna Zorvalo 1795\t1795-06-17\tnone\tvista 87\tlane-a\t'
          '1799-01-01\t\n'
          'P1\tAna Zorvalo\tad41-209-2\tZorvalo\t1699-07-17\thit\tv0164\tlane-b\t\t\n'
          'P2\tPedro Zorvalo\tad37-vernou\tMorier\t1700-01-18\tpartial\tv0012\tlane-c\t1701-01-01\t\n')


class JsonReports(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, 'diario.tsv')
        with open(self.path, 'w', encoding='utf-8') as fh:
            fh.write(DIARIO)

    def tearDown(self):
        self.dir.cleanup()

    def test_list_json_has_the_same_cells_plus_id_and_voided(self):
        code, out, _ = run('--ledger', self.path, 'list', '--person', 'P1', '--json')
        self.assertEqual(code, 0)
        rows = json.loads(out)
        self.assertEqual(len(rows), 2)
        self.assertEqual([r['person_key'] for r in rows], ['P1', 'P1'])
        self.assertEqual([r['source'] for r in rows], ['beniel-bautismos-1793-1798', 'ad41-209-2'])
        self.assertEqual(set(rows[0]), set(L.COLUMNS) | {'id', 'voided'})
        self.assertTrue(rows[0]['id'])
        self.assertFalse(rows[0]['voided'])

    def test_due_json_only_carries_the_rows_due_by_that_day(self):
        code, out, _ = run('--ledger', self.path, 'due', '--on', '1701-01-01', '--json')
        self.assertEqual(code, 0)
        rows = json.loads(out)
        self.assertEqual([r['next_date'] for r in rows], ['1701-01-01'])
        self.assertEqual(rows[0]['person_key'], 'P2')
        code, out, _ = run('--ledger', self.path, 'due', '--on', '1799-12-31', '--json')
        self.assertEqual([r['next_date'] for r in json.loads(out)], ['1701-01-01', '1799-01-01'])

    def test_due_orders_by_next_date(self):
        code, out, _ = run('--ledger', self.path, 'due', '--on', '1800-12-31', '--json')
        self.assertEqual(code, 0)
        days = [r['next_date'] for r in json.loads(out)]
        self.assertEqual(days, sorted(days))
        self.assertEqual(days, ['1701-01-01', '1799-01-01'])

    def test_due_json_and_ics_together_are_refused(self):
        code, out, err = run('--ledger', self.path, 'due', '--ics', '--json')
        self.assertNotEqual(code, 0)
        self.assertIn('pick one', err)

    def test_stats_json_counts_rows_persons_and_each_column(self):
        code, out, _ = run('--ledger', self.path, 'stats', '--json')
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data['rows'], 3)
        self.assertEqual(data['persons'], 2)
        self.assertEqual(data['result'], {'unproven': 1, 'hit': 1, 'partial': 1})
        self.assertEqual(data['agent'], {'lane-a': 1, 'lane-b': 1, 'lane-c': 1})

    def test_stats_by_source_json_gives_the_same_rates_as_numbers(self):
        code, out, _ = run('--ledger', self.path, 'stats', '--by', 'source', '--json')
        self.assertEqual(code, 0)
        rows = json.loads(out)
        self.assertEqual(len(rows), 3)
        for row in rows:
            self.assertEqual(row['rows'], row['hit'] + row['partial'] + row['unproven'] + row['blocked'])
            self.assertEqual(row['hit_rate'], round(row['hit'] / row['rows'], 4))
        self.assertEqual([r['source'] for r in rows], sorted([r['source'] for r in rows],
                                                             key=lambda s: s))


class StatsTable(unittest.TestCase):
    """The plain table of `stats --by source` says how many rows are unproven, so its counts add up to the total."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, 'diario.tsv')
        with open(self.path, 'w', encoding='utf-8') as fh:
            fh.write(DIARIO)

    def tearDown(self):
        self.dir.cleanup()

    def test_the_table_has_an_unproven_column_and_its_counts_reach_the_total(self):
        code, out, _ = run('--ledger', self.path, 'stats', '--by', 'source')
        self.assertEqual(code, 0)
        header, *rows = out.strip().splitlines()
        self.assertEqual(header.split('\t'),
                         ['source', 'rows', 'hit', 'partial', 'none', 'unproven', 'blocked', 'hit_rate',
                          'partial_rate', 'blocked_rate'])
        for line in rows:
            cells = line.split('\t')
            total = int(cells[1])
            counts = sum(int(c) for c in cells[2:7])
            self.assertEqual(counts, total, line)
        self.assertTrue(any(line.split('\t')[5] == '1' for line in rows))  # the unproven row shows up


class AddDryRun(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, 'diario.tsv')

    def tearDown(self):
        self.dir.cleanup()

    def test_add_dry_run_says_what_it_would_log_and_writes_nothing(self):
        code, out, _ = run('--ledger', self.path, 'add', '--person', 'Ana Zorvalo', '--label', 'Ana Zorvalo',
                           '--source', 'FamilySearch', '--query', 'Ana Zorvalo bautismo', '--result', 'hit',
                           '--agent', 'lane-1', '--dry-run')
        self.assertEqual(code, 0)
        self.assertIn('would log:', out)
        self.assertIn('nothing written', out)
        self.assertFalse(os.path.exists(self.path))
        code, out, _ = run('--ledger', self.path, 'add', '--person', 'Ana Zorvalo', '--label', 'Ana Zorvalo',
                           '--source', 'FamilySearch', '--query', 'Ana Zorvalo bautismo', '--result', 'hit',
                           '--agent', 'lane-1')
        self.assertEqual(code, 0)
        self.assertTrue(os.path.exists(self.path))

    def test_add_dry_run_keeps_the_unproven_warning(self):
        code, out, err = run('--ledger', self.path, 'add', '--person', 'Ana Zorvalo', '--source', 'FamilySearch',
                             '--query', 'Ana Zorvalo bautismo', '--result', 'none', '--agent', 'lane-1', '--dry-run')
        self.assertEqual(code, 0)
        self.assertIn('stored as unproven', err)
        self.assertIn('unproven', out)
        self.assertFalse(os.path.exists(self.path))

    def test_add_dry_run_says_when_the_real_run_would_refuse_a_twin(self):
        """The rehearsal runs the twin check too: a search already logged is reported as such, not promised again."""
        args = ('--person', 'Ana Zorvalo', '--label', 'Ana Zorvalo', '--source', 'FamilySearch',
                '--query', 'Ana Zorvalo bautismo', '--result', 'hit', '--agent', 'lane-1')
        self.assertEqual(run('--ledger', self.path, 'add', *args)[0], 0)
        code, out, _ = run('--ledger', self.path, 'add', *args, '--dry-run')
        self.assertEqual(code, 0)
        self.assertIn('would not add: the same search', out)
        self.assertIn('already logged as', out)
        self.assertNotIn('would log:', out)
        self.assertEqual(sum(1 for _ in open(self.path, encoding='utf-8')), 2)  # header and the one row
