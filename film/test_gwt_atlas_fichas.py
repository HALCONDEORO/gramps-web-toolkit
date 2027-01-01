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
        'siguiente_paso': 'Confirmar con el archivo titular la cota y el corte de la serie.',
        'archivo': {'nombre': 'Archivo de Prueba', 'estado': 'deducido'},
        'coleccion': {'plataforma': 'FamilySearch', 'id': '990001', 'ficha': '111222'},
        'series': [
            {'serie': 'Bautismos', 'desde': '1800', 'hasta': '1830',
             'identidad': 'Fórmula de lugar leída en un acta de 1810.',
             'procedencia': 'inventario de película',
             'sin_cota': True,
             'peliculas': [{'film': '000000001', 'desde': '1800', 'hasta': '1815', 'imagenes': 100,
                            'declarado': True},
                           {'film': '000000002', 'desde': '1820', 'hasta': '1830', 'imagenes': 50,
                            'declarado': True}],
             'huecos': [{'desde': '1816', 'hasta': '1819', 'causa': 'hueco de la copia'}]},
            {'serie': 'Matrimonios', 'desde': '1800', 'hasta': '1830',
             'procedencia': 'catálogo del archivo',
             'sin_cota': True,
             'peliculas': [{'film': '000000003', 'desde': '1800', 'hasta': '1830', 'imagenes': 70,
                            'declarado': True}]},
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

    def test_a_gap_of_the_copy_is_declared_as_a_gap_of_the_copy(self):
        ficha = af.Mapa(mapa()).fichas()[1]
        self.assertIn('Sin película en esta colección: 1816-1819', ficha['nota'])
        self.assertIn('El hueco es de la COPIA digital, no del archivo', ficha['nota'])

    def test_a_gap_of_the_archive_says_the_archive(self):
        data = mapa()
        data['series'][0]['huecos'] = [{'desde': '1816', 'hasta': '1819', 'causa': 'hueco del archivo'}]
        ficha = af.Mapa(data).fichas()[1]
        self.assertIn('El hueco es DEL ARCHIVO', ficha['nota'])
        self.assertNotIn('COPIA', ficha['nota'])

    def test_a_gap_nobody_checked_does_not_claim_a_cause(self):
        data = mapa()
        data['series'][0]['huecos'] = [{'desde': '1816', 'hasta': '1819', 'causa': 'sin comprobar'}]
        ficha = af.Mapa(data).fichas()[1]
        self.assertIn('La causa no está comprobada', ficha['nota'])

    def test_counts_are_declared_until_the_map_says_they_were_measured(self):
        declared = af.Mapa(mapa()).fichas()[1]
        self.assertIn('150 imágenes (declarado por la plataforma, no medido imagen a imagen)', declared['nota'])
        measured = mapa()
        for film in measured['series'][0]['peliculas']:
            film['medido'] = True
        ficha = af.Mapa(measured).fichas()[1]
        self.assertIn('150 imágenes (medido imagen a imagen)', ficha['nota'])

    def test_a_series_without_a_count_carries_no_count(self):
        data = mapa()
        for film in data['series'][0]['peliculas']:
            del film['imagenes']
            del film['declarado']
        ficha = af.Mapa(data).fichas()[1]
        self.assertNotIn('imágenes', ficha['nota'])
        self.assertNotIn('películas', ficha['nota'])

    def test_a_deduced_archive_says_so_in_the_ficha(self):
        ficha = af.Mapa(mapa()).fichas()[1]
        self.assertNotIn('archivo_deducido', ficha)
        self.assertEqual(ficha['archivo_estado'], 'deducido')
        self.assertIn('Archivo titular deducido de la colección y de la ficha de catálogo', ficha['nota'])

    def test_a_confirmed_archive_carries_no_deduction(self):
        data = mapa(archivo={'nombre': 'Archivo de Prueba', 'estado': 'confirmado'})
        ficha = af.Mapa(data).fichas()[1]
        self.assertEqual(ficha['archivo_estado'], 'confirmado')
        self.assertNotIn('Archivo titular deducido', ficha['nota'])

    def test_the_access_check_travels_with_the_date(self):
        ficha = af.Mapa(mapa()).fichas()[1]
        self.assertEqual(ficha['acceso'], 'Visor o descarga enlazados')
        self.assertIn('Comprobado sin sesión el 2027-01-01', ficha['nota'])

    def test_the_provenance_of_the_data_travels_with_the_ficha(self):
        out = af.Mapa(mapa()).fichas()
        self.assertEqual(out[1]['procedencia'], 'inventario de película')
        self.assertEqual(out[2]['procedencia'], 'catálogo del archivo')

    def test_an_empty_url_needs_a_reason_and_carries_it(self):
        data = mapa(url='', url_motivo='el catálogo exige sesión y la dirección no se ha comprobado')
        ficha = af.Mapa(data).fichas()[1]
        self.assertEqual(ficha['url'], '')
        self.assertIn('Sin URL: el catálogo exige sesión', ficha['nota'])
        self.assertIn('url_motivo', ficha)

    def test_a_person_named_in_a_note_is_refused(self):
        data = mapa()
        data['fondo']['nota'] = 'Fórmula de lugar del acta de 1836, párroco Juan de Dios Carbonell.'
        with self.assertRaises(ValueError) as caught:
            af.Mapa(data).fichas()
        self.assertIn('names a person (párroco Juan)', str(caught.exception))

    def test_an_honorific_in_capitals_is_caught_too(self):
        for nota in ('Párroco Juan de Dios, según el acta de 1836.', 'El Párroco Juan firmó el acta.',
                     'Don José comparece como testigo.'):
            data = mapa()
            data['fondo']['nota'] = nota
            with self.assertRaises(ValueError, msg=nota):
                af.Mapa(data).fichas()

    def test_a_role_without_a_name_still_passes(self):
        for nota in ('El padre de la parroquia firmó el acta.', 'El párroco de la parroquia, según el acta.'):
            data = mapa()
            data['fondo']['nota'] = nota
            fichas = af.Mapa(data).fichas()
            self.assertIn('padre de la parroquia', fichas[0]['nota']) if 'padre' in nota else None
            self.assertEqual(len(fichas), 3)

    def test_a_note_that_names_a_place_is_fine(self):
        data = mapa()
        data['series'][0]['nota'] = 'La parroquia de San Telmo y la de Santa María del Valle.'
        self.assertIn('San Telmo', af.Mapa(data).fichas()[1]['nota'])

    def test_the_deduced_archive_sentence_is_always_in_the_note(self):
        for ficha in af.Mapa(mapa()).fichas():
            self.assertIn('Archivo titular deducido de la colección y de la ficha de catálogo; no confirmado '
                          'con la diócesis', ficha['nota'])

    def test_counts_carry_the_spanish_thousands_separator(self):
        data = mapa()
        data['series'][0]['peliculas'][0]['imagenes'] = 22034
        ficha = af.Mapa(data).fichas()[1]
        self.assertIn('22.084 imágenes', ficha['nota'])

    def test_the_fund_says_measured_when_every_film_was_measured(self):
        data = mapa()
        for serie in data['series']:
            for film in serie['peliculas']:
                film['medido'] = True
        fondo = af.Mapa(data).fichas()[0]
        self.assertIn('medidas imagen a imagen', fondo['nota'])
        self.assertNotIn('declarada por la plataforma', fondo['nota'])

    def test_a_deduced_archive_whose_note_lost_the_sentence_is_refused(self):
        mapa_objeto = af.Mapa(mapa())
        mapa_objeto.archivo_nota = lambda: ''
        with self.assertRaises(ValueError) as caught:
            mapa_objeto.fichas()
        self.assertIn('the archive is deduced and the ficha does not say so', str(caught.exception))

    def test_the_audit_does_not_claim_the_command_removes_act_references(self):
        audit = af.Mapa(mapa()).auditoria()
        self.assertIn('el mapa es el que falla', audit)

    def test_the_audit_marks_the_deduced_archive_and_the_unmeasured_counts(self):
        audit = af.Mapa(mapa()).auditoria()
        self.assertIn('**Deducido, no confirmado**', audit)
        self.assertIn('**Declaradas, no medidas**', audit)
        self.assertIn('La causa es la que declara el mapa', audit)


class Refusals(unittest.TestCase):

    def refuses(self, data, needle):
        with self.assertRaises(ValueError) as caught:
            af.Mapa(data)
        self.assertIn(needle, str(caught.exception))

    def test_a_missing_url_without_a_reason_is_refused(self):
        data = mapa()
        del data['url']
        self.refuses(data, 'no url and no reason for having none')

    def test_a_url_that_is_not_https_is_refused(self):
        self.refuses(mapa(url='http://example.org/x'), 'the url is not https')

    def test_an_access_value_it_does_not_know_is_refused(self):
        self.refuses(mapa(acceso='Abierto'), "access 'Abierto' is not one of")

    def test_open_images_without_a_without_a_session_date_are_refused(self):
        data = mapa(acceso='Imágenes abiertas')
        del data['acceso_comprobado']
        self.refuses(data, 'the images are open, and the map does not say the day')

    def test_a_municipality_code_that_is_not_five_digits_is_refused(self):
        self.refuses(mapa(ine='9901'), 'not five digits')

    def test_a_series_without_years_is_refused(self):
        data = mapa()
        del data['series'][0]['hasta']
        self.refuses(data, 'Bautismos: hasta is not a year')

    def test_a_series_without_provenance_is_refused(self):
        data = mapa()
        del data['series'][0]['procedencia']
        self.refuses(data, 'Bautismos: the provenance of the data is missing')

    def test_a_series_with_neither_support_nor_the_words_is_refused(self):
        data = mapa()
        del data['series'][0]['peliculas']
        self.refuses(data, 'neither a film and DGS identifier nor the words "sin soporte digital"')

    def test_a_series_declared_without_digital_support_is_accepted(self):
        data = mapa()
        del data['series'][0]['peliculas']
        data['series'][0]['soporte'] = 'sin soporte digital'
        ficha = af.Mapa(data).fichas()[1]
        self.assertIn('Sin soporte digital en esta colección', ficha['nota'])

    def test_a_count_that_is_not_declared_is_refused(self):
        data = mapa()
        del data['series'][0]['peliculas'][0]['declarado']
        self.refuses(data, 'a count that the map does not declare as declared')

    def test_a_gap_without_a_cause_is_refused(self):
        data = mapa()
        del data['series'][0]['huecos'][0]['causa']
        self.refuses(data, 'the gap 1816-1819 has no cause')

    def test_a_gap_with_a_cause_it_does_not_know_is_refused(self):
        data = mapa()
        data['series'][0]['huecos'][0]['causa'] = 'porque sí'
        self.refuses(data, 'has cause')

    def test_a_deduced_archive_the_map_does_not_declare_is_refused(self):
        data = mapa()
        del data['archivo']['estado']
        self.refuses(data, 'does not say the state of the holding archive')

    def test_an_archive_given_as_a_bare_name_is_refused(self):
        self.refuses(mapa(archivo='Archivo de Prueba'), 'the archive state travels apart')

    def test_a_series_with_no_signature_and_no_declaration_is_refused(self):
        data = mapa()
        del data['series'][0]['sin_cota']
        self.refuses(data, 'no signatura and the map does not declare there is none')

    def test_a_map_without_a_cotejo_date_is_refused(self):
        data = mapa()
        del data['fecha_cotejo']
        self.refuses(data, 'no cotejo date')

    def test_a_film_outside_its_series_is_refused(self):
        data = mapa()
        data['series'][0]['peliculas'][0]['desde'] = '1790'
        self.refuses(data, 'falls outside the series')

    def test_two_series_with_the_same_name_are_refused(self):
        data = mapa()
        data['series'][1]['serie'] = 'bautismos'
        self.refuses(data, 'two series are called bautismos')

    def test_a_gap_over_a_film_is_refused_by_main(self):
        data = mapa()
        data['series'][0]['huecos'] = [{'desde': '1810', 'hasta': '1818', 'causa': 'hueco de la copia'}]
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
