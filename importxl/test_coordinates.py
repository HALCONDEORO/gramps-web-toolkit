import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from test_gwt_import_excel import HEAD, MAP, X, make_xlsx


class Coordinates(unittest.TestCase):
    def book(self, d, body, workbook=None, rels=None):
        original = Path(d, 'original.xlsx')
        captured = Path(d, 'edited.xlsx')
        make_xlsx(original, {'People': [HEAD], 'Spare': [HEAD]}, inline=True)
        with zipfile.ZipFile(original) as src, zipfile.ZipFile(captured, 'w') as dest:
            for name in src.namelist():
                text = src.read(name).decode()
                if name == 'xl/worksheets/sheet1.xml':
                    text = text.replace('</sheetData>', body + '</sheetData>')
                elif name == 'xl/workbook.xml' and workbook:
                    text = text.replace(*workbook)
                elif name == 'xl/_rels/workbook.xml.rels' and rels:
                    text = text.replace(*rels)
                dest.writestr(name, text)
        return captured

    def test_bad_coordinates_write_neither_output(self):
        cases = [
            ('<row r="2"><c r="A2"><v>1</v></c><c r="A2"><v>2</v></c></row>', 'repeated column'),
            ('<row r="2"><c r="A2"/><c r="A2"><v>2</v></c></row>', 'repeated column'),
            ('<row r="2"/><row r="2"/>', 'repeated row'),
            ('<row r="2"><c r="A3"/></row>', 'conflicting cell reference'),
        ]
        for body, reason in cases:
            with self.subTest(body=body), tempfile.TemporaryDirectory() as d:
                book = self.book(d, body)
                mapping, result, report = (Path(d, name) for name in ('map.json', 'out.jsonl', 'report.json'))
                mapping.write_text(json.dumps(MAP))
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    code = X.main([str(book), '--mapping', str(mapping), '--batch', 'b', '--out', str(result), '--report', str(report)])
                self.assertEqual(code, 2)
                self.assertIn(reason, err.getvalue())
                self.assertFalse(result.exists() or report.exists())

    def test_repeated_sheet_name_id_or_part_is_refused(self):
        cases = [(('name="Spare"', 'name="People"'), None), (('sheetId="2"','sheetId="1"'), None),
                 (None, ('worksheets/sheet2.xml', 'worksheets/sheet1.xml'))]
        for workbook, rels in cases:
            with self.subTest(workbook=workbook, rels=rels), tempfile.TemporaryDirectory() as d:
                with self.assertRaisesRegex(X.MappingError, 'repeated sheet'):
                    X.read_workbook(self.book(d, '', workbook, rels))

    def test_sparse_implicit_and_explicit_positions_still_work(self):
        with tempfile.TemporaryDirectory() as d:
            body = '<row><c><v>1</v></c><c r="D2"><v>1900</v></c></row><row r="5"><c><v>2</v></c></row>'
            self.assertEqual(X.read_workbook(self.book(d, body))['People'][2], {0: '1', 3: '1900'})
            self.assertEqual(X.read_workbook(self.book(d, body))['People'][5], {0: '2'})

    def test_relationship_conflict_and_equivalent_sheet_labels_write_nothing(self):
        cases = [
            (None, ('</Relationships>', '<Relationship Id="rId1" Target="worksheets/sheet2.xml"/></Relationships>'), 'repeated workbook relationship'),
            (('sheetId="2"', 'sheetId="01"'), None, 'repeated sheet'),
            (('name="Spare"', 'name="people"'), None, 'repeated sheet'),
        ]
        for workbook, rels, reason in cases:
            with self.subTest(workbook=workbook, rels=rels), tempfile.TemporaryDirectory() as d:
                book = self.book(d, '', workbook, rels)
                mapping, result, report = (Path(d, name) for name in ('map.json', 'out.jsonl', 'report.json'))
                mapping.write_text(json.dumps(MAP))
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    code = X.main([str(book), '--mapping', str(mapping), '--batch', 'b', '--out', str(result), '--report', str(report)])
                self.assertEqual(code, 2)
                self.assertIn(reason, err.getvalue())
                self.assertFalse(result.exists() or report.exists())
