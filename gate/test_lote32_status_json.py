"""Lote 32: `gwt-gate status --json` saca un unico documento, con las ultimas llamadas dentro."""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gwt_gate as G


class Clock:
    def __init__(self, t=1_000_000.0):
        self.t, self.slept = t, []

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.slept.append(s)
        self.t += s


class StatusJson(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.clock = Clock()

    def tearDown(self):
        self.tmp.cleanup()

    def gate(self, **kw):
        return G.Gate(self.tmp.name, clock=self.clock, sleep=self.clock.sleep, **kw)

    def run_(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = G.main(['--dir', self.tmp.name, *argv])
            except SystemExit as e:
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def test_status_json_is_one_document_with_the_last_calls_inside(self):
        g = self.gate(start=10)
        g.wait('lane-uno')
        g.wait('lane-dos')
        code, out, _ = self.run_('status', '--json')
        self.assertEqual(code, 0)
        state = json.loads(out)  # one document: the whole of stdout parses
        self.assertEqual(state['gap_s'], 10)
        self.assertEqual(state['paused_for_s'], 0)
        self.assertEqual([line.split(' ', 1)[1] for line in state['last_calls']],
                         ['call lane-uno gap=10', 'call lane-dos gap=10'])  # the log line, timestamp and all

    def test_status_json_without_a_log_still_parses(self):
        code, out, _ = self.run_('status', '--json')
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)['last_calls'], [])

    def test_without_the_flag_the_status_line_and_the_calls_are_the_same(self):
        g = self.gate(start=10)
        g.wait('lane-uno')
        code, out, _ = self.run_('status')
        self.assertEqual(code, 0)
        first, rest = out.splitlines()[0], out.splitlines()[1:]
        self.assertEqual(json.loads(first)['gap_s'], 10)  # the status line alone is still JSON
        self.assertEqual([line.split(' ', 1)[1] for line in rest],
                         ['call lane-uno gap=10'])  # and the calls follow it, as before
        self.assertNotIn('last_calls', first)


if __name__ == '__main__':
    unittest.main()
