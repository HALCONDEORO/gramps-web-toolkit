#!/usr/bin/env python3
"""Tests for gwt-atlas-fichas: the fichas and the audit written from a closed collection map."""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import gwt_atlas_fichas as af


def mapa(**changes):
    """An invented closed map: a parish of a made-up town, three films, one gap, one deduced archive."""
    data = {
        'municipio': 'Villanueva del Rio',
        'ine': '99001',
        'punto': 'San Telmo',
        'provincia': 'Murcia',
        'codigo_territorio': '30',
        'url': 'https://example.org/coleccion/990001',
        'acceso': 'Visor o descarga enlazados',
        'acceso_comprobado': {'sin_sesion': '2027-01-01',
                              'nota': 'la colección y el visor abren sin cuenta; la imagen pide una cuenta gratuita.'},
        'fecha_cotejo': '2027-01-01',
        'archivo': {'nombre': 'Archivo de Prueba', 'estado': 'deducido'},
        'coleccion': {'plataforma': 'FamilySearch', 'id': '990001', 'ficha': '111222'},
        'series': [
            {'serie': 'Bautismos', 'desde': '1800', 'hasta': '1830',
             'identidad': 'Fórmula de lugar leída en un acta de 1810.',
             'peliculas': [{'film': '000000001', 'desde': '1800', 'hasta': '1815', 'imagenes': 100},
                           {'film': '000000002', 'desde': '1820', 'hasta': '1830', 'imagenes': 50}],
             'huecos': [{'desde': '1816', 'hasta': '1819'}]},
            {'serie': 'Matrimonios', 'desde': '1800', 'hasta': '1830',
             'peliculas': [{'film': '000000003', 'desde': '1800', 'hasta': '1830', 'imagenes': 70}]},
        ],
        'fondo': {'desde': '1800', 'hasta': '1830'},
    }
    data.update(changes)
    return data


class Fichas(unittest.TestCase):

    def test_one_ficha_per_series_plus_the_fund(self):
        out = af.Mapa(mapa()).fichas()
        self.assertEqual([f['serie'] for f in out], ['Registros sacramentales', 'Bautismos', 'Matrimonios'])
        self.assertEqual(out[0]['nivel'], 'Fondo de reproducción')
        self.assertEqual(out[1]['nivel'], 'Guía de serie parroquial')

    def test_the_film_inventory_does_not_travel(self):
        out = json.dumps(af.Mapa(mapa()).fichas(), ensure_ascii=False)
        self.assertNotIn('000000001', out)
        self.assertNotIn('000000002', out)
        self.assertIn('2 películas (1800-1815, 1820-1830)', out)

    def test_a_gap_is_declared_as_a_gap_of_the_copy(self):
        ficha = af.Mapa(mapa()).fichas()[1]
        self.assertIn('Sin película en esta colección: 1816-1819', ficha['nota'])
        self.assertIn('El hueco es de la copia digital, no del archivo', ficha['nota'])

    def test_counts_are_declared_until_the_map_says_they_were_measured(self):
        declared = af.Mapa(mapa()).fichas()[1]
        self.assertIn('150 imágenes (declarado por la plataforma, no medido imagen a imagen)', declared['nota'])
        measured = mapa()
        for film in measured['series'][0]['peliculas']:
            film['medido'] = True
        ficha = af.Mapa(measured).fichas()[1]
        self.assertIn('150 imágenes (medido imagen a imagen)', ficha['nota'])

    def test_a_deduced_archive_says_so_in_the_ficha(self):
        ficha = af.Mapa(mapa()).fichas()[1]
        self.assertTrue(ficha['archivo_deducido'])
        self.assertIn('Archivo titular DEDUCIDO, no confirmado con el archivo', ficha['nota'])

    def test_a_confirmed_archive_carries_no_deduction(self):
        data = mapa(archivo={'nombre': 'Archivo de Prueba', 'estado': 'confirmado'})
        ficha = af.Mapa(data).fichas()[1]
        self.assertNotIn('archivo_deducido', ficha)
        self.assertNotIn('DEDUCIDO', ficha['nota'])

    def test_the_access_check_travels_with_the_date(self):
        ficha = af.Mapa(mapa()).fichas()[1]
        self.assertEqual(ficha['acceso'], 'Visor o descarga enlazados')
        self.assertIn('Comprobado sin sesión el 2027-01-01', ficha['nota'])

    def test_the_audit_marks_the_deduced_archive_and_the_unmeasured_counts(self):
        audit = af.Mapa(mapa()).auditoria()
        self.assertIn('**Deducido, no confirmado**', audit)
        self.assertIn('**Declaradas, no medidas**', audit)
        self.assertIn('Huecos de la COPIA, no del archivo', audit)


class Refusals(unittest.TestCase):

    def refuses(self, data, needle):
        with self.assertRaises(ValueError) as caught:
            af.Mapa(data)
        self.assertIn(needle, str(caught.exception))

    def test_a_missing_url_is_refused(self):
        data = mapa()
        del data['url']
        self.refuses(data, 'the map has no url')

    def test_a_url_that_is_not_https_is_refused(self):
        self.refuses(mapa(url='http://example.org/x'), 'the url is not https')

    def test_an_access_value_it_does_not_know_is_refused(self):
        self.refuses(mapa(acceso='Abierto'), 'access \'Abierto\' is not one of')

    def test_a_municipality_code_that_is_not_five_digits_is_refused(self):
        self.refuses(mapa(ine='9901'), 'not five digits')

    def test_a_series_without_years_is_refused(self):
        data = mapa()
        del data['series'][0]['hasta']
        self.refuses(data, 'Bautismos: hasta is not a year')

    def test_a_film_outside_its_series_is_refused(self):
        data = mapa()
        data['series'][0]['peliculas'][0]['desde'] = '1790'
        self.refuses(data, 'falls outside the series')

    def test_two_series_with_the_same_name_are_refused(self):
        data = mapa()
        data['series'][1]['serie'] = 'bautismos'
        self.refuses(data, 'two series are called bautismos')

    def test_an_archive_state_it_cannot_read_is_refused(self):
        self.refuses(mapa(archivo={'nombre': 'Archivo de Prueba', 'estado': 'quizá'}),
                     'archive state \'quiza\' is not one of')

    def test_a_gap_over_a_film_is_refused_by_main(self):
        data = mapa()
        data['series'][0]['huecos'] = [{'desde': '1810', 'hasta': '1818'}]
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'mapa.json')
            out = os.path.join(tmp, 'fichas.json')
            with open(path, 'w', encoding='utf-8') as fh:
                json.dump(data, fh)
            self.assertEqual(af.main(['--mapa', path, '--out', out]), 2)
            self.assertFalse(os.path.exists(out))

    def test_a_map_that_is_not_json_exits_2_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'mapa.json')
            out = os.path.join(tmp, 'fichas.json')
            with open(path, 'w', encoding='utf-8') as fh:
                fh.write('no soy json')
            self.assertEqual(af.main(['--mapa', path, '--out', out]), 2)
            self.assertFalse(os.path.exists(out))


class Output(unittest.TestCase):

    def test_it_writes_the_fichas_and_the_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'mapa.json')
            out = os.path.join(tmp, 'fichas.json')
            audit = os.path.join(tmp, 'auditoria.md')
            with open(path, 'w', encoding='utf-8') as fh:
                json.dump(mapa(), fh)
            self.assertEqual(af.main(['--mapa', path, '--out', out, '--auditoria', audit]), 0)
            with open(out, encoding='utf-8') as fh:
                fichas = json.load(fh)
            with open(audit, encoding='utf-8') as fh:
                text = fh.read()
            self.assertEqual(len(fichas), 3)
            self.assertIn('Auditoría por campo', text)
            self.assertIn('San Telmo', text)


if __name__ == '__main__':
    unittest.main()
