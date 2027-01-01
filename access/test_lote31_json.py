"""Lote 31: `gwt-access list --json` y `gwt-access corpus --json` dan las mismas filas que la tabla, como objetos."""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gwt_access as A

CORPUS = ("intitule,institution,id_institution,url_site,type_document,lieu,theme,periode,observations\n"
          "X. Etat civil,archives departementales de Zed,FRAD999,https://zed.example/,etat civil,Zed,,18e siecle|19e siecle,\n"
          "X. Matricules,archives departementales de Zed,FRAD999,https://zed.example/,matricules militaires,Zed,,19e siecle,\n"
          "Y. Etat civil,archives departementales de Wye,FRAD998,https://wye.example/,etat civil,Wye,,19e siecle,\n")


class AccessJson(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.m = os.path.join(self.d.name, "a.tsv")
        self.c = os.path.join(self.d.name, "c.csv")
        with open(self.c, "w", encoding="utf-8") as fh:
            fh.write(CORPUS)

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

    def test_list_json_is_the_same_rows_as_the_table(self):
        self.run_("set", "Archivo Uno", "--viewer", "js", "--captcha", "no", "--kind", "municipal")
        self.run_("set", "Archivo Dos", "--viewer", "pdf", "--captcha", "yes", "--kind", "parish")
        code, out, _ = self.run_("list")
        self.assertEqual(code, 0)
        table = [line.split("\t") for line in out.splitlines()]
        code, out, _ = self.run_("list", "--json")
        self.assertEqual(code, 0)
        rows = json.loads(out)
        self.assertEqual([[r[c] for c in A.COLS[:8]] for r in rows], table)  # same eight columns, same order

    def test_list_json_keeps_the_filters(self):
        self.run_("set", "Archivo Uno", "--viewer", "js", "--captcha", "no")
        self.run_("set", "Archivo Dos", "--viewer", "pdf", "--captcha", "yes")
        code, out, _ = self.run_("list", "--json", "--captcha", "no")
        self.assertEqual(code, 0)
        self.assertEqual([r["archive"] for r in json.loads(out)], ["Archivo Uno"])
        code, out, _ = self.run_("list", "--json", "--viewer", "pdf")
        self.assertEqual([r["archive"] for r in json.loads(out)], ["Archivo Dos"])

    def test_corpus_json_is_the_same_rows_as_the_table(self):
        code, out, _ = self.run_("corpus", self.c, "--place", "zed", "--type", "etat civil")
        self.assertEqual(code, 0)
        table = [line.split("\t") for line in out.splitlines()]
        code, out, _ = self.run_("corpus", self.c, "--place", "zed", "--type", "etat civil", "--json")
        self.assertEqual(code, 0)
        rows = json.loads(out)
        self.assertEqual([[r["institution"], r["lieu"], r["type_document"], r["periode"], r["url_site"]]
                          for r in rows], table)
        self.assertEqual(rows[0]["periode"], "18e siecle, 19e siecle")  # the two periods, joined as the table does

    def test_corpus_json_says_nothing_found_with_an_empty_list_and_exit_one(self):
        code, out, _ = self.run_("corpus", self.c, "--place", "nowhere", "--json")
        self.assertEqual((code, json.loads(out)), (1, []))

    def test_without_the_flag_the_tables_are_the_same(self):
        self.run_("set", "Archivo Uno", "--viewer", "js", "--captcha", "no")
        _, out, _ = self.run_("list")
        self.assertTrue(out.startswith("Archivo Uno\t"))
        self.assertNotIn("{", out)
        _, out, _ = self.run_("corpus", self.c, "--place", "wye")
        self.assertTrue(out.startswith("archives departementales de Wye\t"))
        self.assertNotIn("{", out)


if __name__ == "__main__":
    unittest.main()
