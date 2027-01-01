"""Lote 33: `gwt-access set --json` da la fila que acaba de escribir como un objeto."""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gwt_access as A


class SetJson(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.m = os.path.join(self.d.name, "a.tsv")

    def tearDown(self):
        self.d.cleanup()

    def run_(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = A.main(["--map", self.m, *argv])
            except SystemExit as e:
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def test_set_json_is_the_same_row_as_the_table(self):
        args = ("set", "Archivo Uno", "--kind", "municipal", "--viewer", "js", "--captcha", "no",
                "--download", "no", "--index", "yes", "--writes", "no", "--url", "https://uno.example/")
        code, out, _ = self.run_(*args)
        self.assertEqual(code, 0)
        table = out.rstrip("\n").split("\t")
        code, out, _ = self.run_(*args, "--json")
        self.assertEqual(code, 0)
        row = json.loads(out)
        self.assertEqual([row[c] for c in A.COLS], table)  # the same row, column by column
        self.assertEqual(row["archive"], "Archivo Uno")
        self.assertEqual(row["viewer"], "js")
        self.assertEqual(row["url"], "https://uno.example/")

    def test_set_json_writes_the_row_it_says_it_wrote(self):
        code, out, _ = self.run_("set", "Archivo Dos", "--kind", "parish", "--json")
        self.assertEqual(code, 0)
        row = json.loads(out)
        self.assertEqual(A.load(self.m)["archivo dos"], row)  # what it printed is what is on disk

    def test_without_the_flag_the_row_is_the_table(self):
        code, out, _ = self.run_("set", "Archivo Uno", "--viewer", "js")
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("Archivo Uno\t"))
        self.assertNotIn("{", out)


if __name__ == "__main__":
    unittest.main()
