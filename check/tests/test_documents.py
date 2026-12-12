import copy
import hashlib
import json

from gwt_check import selftest
from gwt_check.cli import main


def run(tmp_path, capsys, d, reviews=None, *flags, stale=False):
    path = tmp_path / 'dump.json'
    path.write_text(json.dumps({'tree': 'invented', 'objects': d}), encoding='utf-8')
    args = ['documentos', str(path), *flags]
    if reviews is not None:
        manifest = tmp_path / 'review.json'
        sha = '0' * 64 if stale else hashlib.sha256(path.read_bytes()).hexdigest()
        manifest.write_text(json.dumps({'dump_sha256': sha, 'revisiones': reviews}), encoding='utf-8')
        args.extend(['--evidencia', str(manifest)])
    code = main(args)
    out, err = capsys.readouterr()
    return code, json.loads(out) if out else None, err


def row(data, key, gid, field):
    group = 'personas' if key == 'persona' else 'parejas'
    return next(r['documentos'][field] for r in data[group] if r[key] == gid)


def test_document_state_distinguishes_original_from_citation_and_media(tmp_path, capsys):
    for level in ('pista', 'indice', 'original_cotejado', None):
        d = selftest.clean_tree()
        d['citations'][0]['page'] = 'Acta original cotejada (texto sintético, no recibo)'
        d['people'][0]['primary_name']['first_name'] = 'Zorvalo'
        d['notes'][0]['text'] = 'Nota ficticia para control privado'
        d['media'][0]['path'] = 'partida-ficticia.jpg'
        reviews = [{'evento': 'E0001', 'cita': 'C0001', 'nivel': level}] if level else None
        code, output, _ = run(tmp_path, capsys, d, reviews)
        assert code == 0
        assert row(output, 'persona', 'I0001', 'nacimiento') == [
            {'evento': 'E0001', 'estado': level or 'no_verificada'}]
        assert row(output, 'persona', 'I0001', 'entierro') == [{'estado': 'sin_evento'}]
        encoded = json.dumps(output)
        assert all(text not in encoded for text in ('Acta original', 'Zorvalo', 'Nota ficticia', 'partida-ficticia.jpg'))


def test_person_and_family_event_types_are_not_substitutes(tmp_path, capsys):
    d = selftest.clean_tree()
    e = d['events'][0]
    e.update(type='Baptism', citation_list=[])
    p = d['people'][0]
    death = copy.deepcopy(e)
    death.update(type='Burial', handle='testBurial', gramps_id='E0999')
    d['events'].append(death)
    p['event_ref_list'].append({'ref': 'testBurial', 'role': 'Primary'})
    code, out, _ = run(tmp_path, capsys, d, None, '--directos', 'I0001')
    assert code == 0
    assert row(out, 'persona', 'I0001', 'nacimiento') == [{'estado': 'sin_evento'}]
    assert row(out, 'persona', 'I0001', 'bautismo') == [{'evento': 'E0001', 'estado': 'sin_cita'}]
    assert row(out, 'persona', 'I0001', 'defuncion') == [{'estado': 'sin_evento'}]
    assert row(out, 'persona', 'I0001', 'entierro') == [{'evento': 'E0999', 'estado': 'sin_cita'}]
    assert row(out, 'pareja', 'F0001', 'matrimonio')[0]['evento'] == 'E0201'
    assert {'I0002', 'I0003'} <= {r['persona'] for r in out['personas']}
    assert 'I0008' not in {r['persona'] for r in out['personas']}
    p['event_ref_list'][0]['role'] = 'Godparent'
    d['families'][0]['event_ref_list'] = []
    _, out, _ = run(tmp_path, capsys, d, None, '--directos', 'I0001')
    assert row(out, 'persona', 'I0001', 'bautismo') == [{'estado': 'sin_evento'}]
    assert row(out, 'pareja', 'F0001', 'matrimonio') == [{'estado': 'sin_evento'}]


def test_unattached_stale_or_duplicate_evidence_fails_whole_report(tmp_path, capsys):
    d = selftest.clean_tree()
    r = {'evento': 'E0001', 'cita': 'C0001', 'nivel': 'original_cotejado'}
    for reviews, stale in [([r], True), ([r, r], False), ([{**r, 'cita': 'C0002'}], False),
                           ([{**r, 'nivel': 'guess'}], False)]:
        code, out, err = run(tmp_path, capsys, d, reviews, stale=stale)
        assert (code, out) == (2, None) and err


def test_private_reference_is_not_treated_as_a_missing_event(tmp_path, capsys):
    d = selftest.clean_tree()
    d['people'][0]['event_ref_list'][0]['private'] = True
    code, out, _ = run(tmp_path, capsys, d)
    assert code == 0
    assert row(out, 'persona', 'I0001', 'nacimiento') == [{'estado': 'no_verificada'}]
    assert 'E0001' not in json.dumps(out)
