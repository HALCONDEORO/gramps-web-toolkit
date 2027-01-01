"""La etiqueta de un TSV de personas: una celda vacia cae al nombre, y una columna que falta tambien."""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gwt_corpus as C


class TsvLabel(unittest.TestCase):
    def write(self, text):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = os.path.join(tmp.name, 'personas.tsv')
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(text)
        return path

    def test_a_missing_label_column_falls_back_to_the_name(self):
        path = self.write('key\tgiven\tsurname\nk-uno\tAna\tIbarvex Zubvex\n')
        self.assertEqual([p['label'] for p in C.tsv_people(path)], ['Ana Ibarvex Zubvex'])

    def test_an_empty_label_cell_falls_back_to_the_name(self):
        # a label column that is there but empty is not a label: the row is still labelled with the name
        path = self.write('key\tgiven\tsurname\tlabel\nk-uno\tAna\tIbarvex Zubvex\t\n')
        self.assertEqual([p['label'] for p in C.tsv_people(path)], ['Ana Ibarvex Zubvex'])

    def test_a_label_in_the_file_is_kept(self):
        path = self.write('key\tgiven\tsurname\tlabel\nk-uno\tAna\tIbarvex Zubvex\tAna I. (la molinera)\n')
        self.assertEqual([p['label'] for p in C.tsv_people(path)], ['Ana I. (la molinera)'])


if __name__ == '__main__':
    unittest.main()
