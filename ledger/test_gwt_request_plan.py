import datetime
import json

import pytest

import gwt_request_plan as P


GAPS = {'schema_version': 1, 'people': [
    {'person': 'I-ab01', 'missing': ['birth', 'death'], 'priority': 'link-unproven', 'generation': 2},
], 'couples': [
    {'couple': ['I-Z9', 'I-Y8'], 'child_slot': 3, 'missing': ['marriage']},
    {'couple': ['I-Y8', 'I-Z9'], 'child_slot': 9, 'missing': ['marriage']},
    {'couple': ['I-X7'], 'child_slot': 4, 'missing': ['marriage']},
]}
BIRTH = 'birth:I-ab01'
DEATH = 'death:I-ab01'
MARRIAGE = 'marriage:I-Y8+I-Z9'
ADDRESS = 'archivo@example.org'
CASE = {'custodian': 'Archivo de Ejemplo', 'to': ADDRESS, 'route': 'mail',
        'reference': 'Libro X, folio 24v', 'reviewed_through': '2026-12-13'}


def sent(key, **fields):
    return {**{'to': ADDRESS, 'id': 'm1', 'date': '2026-12-12', 'topic': f'acta/{key}'}, **fields}


def build(*, cases=None, mail=None, hints=None, as_of=datetime.date(2026, 12, 13)):
    return {row['key']: row for row in P.plan(GAPS, cases or {}, mail, hints or {}, as_of)}


def test_inventory_joins_one_row_per_act_and_keeps_incomplete_couple():
    rows = build()
    assert list(rows) == [BIRTH, DEATH, MARRIAGE, 'marriage:slot-4']
    assert rows['marriage:slot-4']['status'] == 'unresolved-couple'
    assert rows[BIRTH]['priority'] == 'link-unproven'


def test_only_one_valid_matched_act_marker_is_already_requested():
    rows = build(cases={BIRTH: CASE}, mail=[sent(BIRTH, subject='Orientación anterior'), sent(DEATH, id='m2')])
    assert rows[BIRTH]['status'] == 'already-requested'
    assert rows[BIRTH]['sent'] == [{'id': 'm1', 'date': '2026-12-12'}]
    assert rows[DEATH]['status'] == 'already-requested'
    assert rows[MARRIAGE]['status'] == 'unverified-route'
    assert 'Orientación' not in json.dumps(rows, ensure_ascii=False)


def test_same_subject_recipient_or_reference_is_not_evidence_of_an_exact_request():
    generic = {'to': ADDRESS, 'id': 'm1', 'date': '2026-12-12', 'topic': 'orientacion',
               'subject': 'Petición', 'ref': CASE['reference']}
    rows = build(cases={BIRTH: CASE}, mail=[generic])
    assert rows[BIRTH]['status'] == 'candidate-for-review'
    assert rows[BIRTH]['reviewed_through'] == '2026-12-13'
    assert rows[BIRTH]['related_count'] == 1
    assert rows[BIRTH]['sent'] == []


def test_unreviewed_including_empty_export_never_means_not_requested():
    for mail, check in [(None, CASE), ([], {**CASE, 'reviewed_through': ''})]:
        assert build(cases={BIRTH: check}, mail=mail)[BIRTH]['status'] == 'unverified-history'


def test_history_with_more_recent_unclassified_mail_requires_recheck():
    later = {'to': ADDRESS, 'id': 'recent', 'date': '2026-12-14', 'topic': 'orientación'}
    assert build(cases={BIRTH: CASE}, mail=[later])[BIRTH]['status'] == 'unverified-history'


@pytest.mark.parametrize('route', ['wait', 'review', 'blocked'])
def test_route_restrictions_win_for_unrequested_records(route):
    assert build(cases={BIRTH: {**CASE, 'route': route}}, mail=[])[BIRTH]['status'] == route


def test_held_route_stays_visible_even_if_the_act_was_requested_before():
    row = build(cases={BIRTH: {**CASE, 'route': 'blocked'}}, mail=[sent(BIRTH)])[BIRTH]
    assert (row['status'], row['route']) == ('already-requested', 'blocked')


def test_index_or_catalogue_never_overrides_unknown_custody_or_reference():
    hints = {BIRTH: [{'archive': 'Catálogo de Ejemplo', 'series': 'Bautismos', 'access': 'letter'}]}
    assert build(hints=hints)[BIRTH]['status'] == 'unverified-route'
    case = {**CASE, 'reference': ''}
    assert build(cases={BIRTH: case}, mail=[], hints=hints)[BIRTH]['status'] == 'unverified-reference'


def test_catalogue_join_only_copies_minimal_fields_of_the_right_act(tmp_path):
    path = tmp_path / 'leads.jsonl'
    where = {'archive': 'Ejemplo', 'access': 'letter', 'series': 'Bautismos', 'url': 'https://example.org/?person=hidden'}
    path.write_text(json.dumps({'person': 'I-ab01', 'gap': 'birth-uncited', 'where': where}) + '\n' +
                    json.dumps({'person': 'I-ab01', 'gap': 'marriage-missing', 'where': where}) + '\n')
    assert P.load_hints(path) == {BIRTH: [{k: v for k, v in where.items() if k != 'url'}]}


def test_cli_no_output_on_bad_or_mismatched_case(tmp_path, capsys):
    path = tmp_path / 'gaps.json'
    path.write_text(json.dumps(GAPS))
    cases = tmp_path / 'cases.tsv'
    cases.write_text('key\tcustodian\tto\troute\treference\treviewed_through\n'
                     'birth:I-other\tEjemplo\tarchivo@example.org\tmail\tLibro X\t2026-12-13\n')
    assert P.main([str(path), '--cases', str(cases)]) == 2
    assert not capsys.readouterr().out


def test_bad_export_is_not_an_empty_verified_history(tmp_path):
    for data in ('{}', '{"subject":"un borrador","to":"archivo@example.org"}', '[null]'):
        path = tmp_path / 'sent.json'
        path.write_text(data)
        with pytest.raises(ValueError):
            P.load_history([path])


def test_cli_output_does_not_echo_contacts_names_or_free_text(tmp_path, capsys):
    gaps = tmp_path / 'gaps.json'
    gaps.write_text(json.dumps(GAPS | {'root': 'Don Zorvalo'}))
    cases = tmp_path / 'cases.tsv'
    cases.write_text('key\tcustodian\tto\troute\treference\treviewed_through\n' +
                     f'{BIRTH}\tArchivo de Ejemplo\t{ADDRESS}\tmail\tLibro X\t2026-12-13\n')
    history = tmp_path / 'sent.tsv'
    history.write_text('destino\tasunto\tid_gmail\tfecha\ttema\n' + f'{ADDRESS}\tPrivado\tm1\t12/12/2026\tacta/{BIRTH}\n')
    assert P.main([str(gaps), '--cases', str(cases), '--sent', str(history)]) == 0
    text = capsys.readouterr().out
    assert all(secret not in text for secret in (ADDRESS, 'Privado', 'Don Zorvalo'))
    assert json.loads(text)['requests'][0]['status'] == 'already-requested'


def test_explicit_checked_empty_history_supports_new_candidate():
    rows = build(cases={BIRTH: CASE}, mail=[])
    assert rows[BIRTH]['status'] == 'candidate-for-review'
    assert rows[BIRTH]['reference'] == CASE['reference']


def test_multiple_acts_in_a_single_message_are_distinct_requests():
    rows = build(mail=[sent(BIRTH), sent(BIRTH), sent(DEATH)])
    assert rows[BIRTH]['sent'] == rows[DEATH]['sent'] == [{'id': 'm1', 'date': '2026-12-12'}]


def test_missing_case_route_address_is_not_inferred_from_mail_or_catalogue():
    row = build(cases={BIRTH: {**CASE, 'to': ''}}, mail=[sent(DEATH)])[BIRTH]
    assert row['status'] == 'unverified-route'


def test_duplicate_or_partial_inputs_fail_without_a_report(tmp_path, capsys):
    gaps = tmp_path / 'gaps.json'
    gaps.write_text(json.dumps(GAPS))
    cases = tmp_path / 'cases.tsv'
    head = 'key\tcustodian\tto\troute\treference\treviewed_through\n'
    row = f'{BIRTH}\tArchivo de Ejemplo\t{ADDRESS}\tmail\tLibro X\t2026-12-13\n'
    for bad in (row + row, row + f'{DEATH}\tEjemplo'):
        cases.write_text(head + bad)
        assert P.main([str(gaps), '--cases', str(cases)]) == 2
        assert not capsys.readouterr().out


def test_a_bare_key_is_not_an_attestation_of_a_request():
    mail = [{'to': ADDRESS, 'id': 'm1', 'date': '2026-12-12', 'topic': BIRTH}]
    assert build(mail=mail)[BIRTH]['status'] == 'unverified-route'


def test_stale_history_review_does_not_read_as_current():
    assert build(cases={BIRTH: CASE}, mail=[], as_of=datetime.date(2026, 12, 14))[BIRTH]['status'] == \
        'unverified-history'
