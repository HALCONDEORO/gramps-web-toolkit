"""`void --dry-run` and `mark --dry-run`: the same checks, the same messages, and not a row written."""
import io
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
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class VoidDryRun(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, 'diario.tsv')
        run('--ledger', self.path, 'add', '--person', 'Ana Zorvalo', '--label', 'Ana Zorvalo',
            '--source', 'FamilySearch', '--query', 'Ana Zorvalo bautismo', '--result', 'hit', '--agent', 'lane-1')

    def tearDown(self):
        self.dir.cleanup()

    def test_void_dry_run_prints_the_rows_and_writes_no_void(self):
        before = open(self.path, encoding='utf-8').read()
        code, out, err = run('--ledger', self.path, 'void', '--person', 'Ana Zorvalo', '--source', 'FamilySearch',
                             '--query', 'Ana Zorvalo bautismo', '--reason', 'logged twice', '--dry-run')
        self.assertEqual(code, 0)
        self.assertIn('would void 1 row(s)', out)
        self.assertIn('nothing written', out)
        self.assertNotIn('voided 1 row', err)  # the real run says that; the rehearsal does not
        self.assertEqual(open(self.path, encoding='utf-8').read(), before)
        code, out, err = run('--ledger', self.path, 'void', '--person', 'Ana Zorvalo', '--source', 'FamilySearch',
                             '--query', 'Ana Zorvalo bautismo', '--reason', 'logged twice')
        self.assertEqual(code, 0)
        self.assertIn('voided 1 row', err)

    def test_void_dry_run_still_refuses_when_there_is_nothing_to_void(self):
        code, out, err = run('--ledger', self.path, 'void', '--person', 'Otra Persona', '--source', 'FamilySearch',
                             '--query', 'nada', '--reason', 'x', '--dry-run')
        self.assertNotEqual(code, 0)
        self.assertIn('no row to void', err)


class MarkDryRun(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, 'diario.tsv')

    def tearDown(self):
        self.dir.cleanup()

    def mark(self, *extra):
        return run('--ledger', self.path, 'mark', '--ark', 'ark:/demo/1', '--image-from', '10', '--image-to', '12',
                   '--reader', 'lane-a', '--date', '1900-01-02', '--result', 'negative', '--ref', 'v0001', *extra)

    def test_mark_dry_run_says_what_it_would_record_and_writes_nothing(self):
        code, out, _ = self.mark('--dry-run')
        self.assertEqual(code, 0)
        self.assertIn('would mark ark:/demo/1 images 10-12 as negative by lane-a', out)
        self.assertIn('nothing written', out)
        self.assertFalse(os.path.exists(self.path))
        code, out, _ = self.mark()
        self.assertEqual(code, 0)
        self.assertTrue(os.path.exists(self.path))
