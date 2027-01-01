"""Lote 33: `gwt-gate challenge --json` dice el proveedor que ha encontrado, o null cuando no hay muro."""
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

WALL = b'<html><head><title>Just a moment...</title></head><body>cf-chl</body></html>'
FREE = b'<html><body><p>normal page</p></body></html>'


class ChallengeJson(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def run_(self, body, *argv):
        path = os.path.join(self.tmp.name, 'page.html')
        with open(path, 'wb') as fh:
            fh.write(body)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = G.main(['--dir', self.tmp.name, 'challenge', path, *argv])
            except SystemExit as e:
                code = e.code
        return code, out.getvalue()

    def test_challenge_json_names_the_vendor_and_keeps_exit_zero(self):
        code, out = self.run_(WALL, '--json')
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {'vendor': 'cloudflare'})

    def test_challenge_json_says_null_when_there_is_no_wall_and_exits_one(self):
        code, out = self.run_(FREE, '--json')
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out), {'vendor': None})

    def test_without_the_flag_the_answer_is_the_same_word(self):
        code, out = self.run_(WALL)
        self.assertEqual((code, out.strip()), (0, 'cloudflare'))
        code, out = self.run_(FREE)
        self.assertEqual((code, out.strip()), (1, 'none'))


if __name__ == "__main__":
    unittest.main()
