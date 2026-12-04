"""Requests to archives: due dates, the .ics export and costs. Every name and archive here is invented."""
import io, json, os, sys, tempfile, unittest
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gwt_ledger as L


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = L.main(list(argv))
        except SystemExit as e:
            code = e.code
    return code, out.getvalue()


def unfold(text):
    """The calendar's logical lines: a CRLF followed by a space continues the line before (RFC 5545 3.1)."""
    return text.replace('\r\n ', '').split('\r\n')


class LedgerDir(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.ledger = os.path.join(self.dir.name, 'buscado.tsv')
        self.base = ('--ledger', self.ledger)

    def tearDown(self):
        self.dir.cleanup()

    def request(self, *extra):
        code, out = run(*self.base, 'request', 'add', '--person', 'Ana Zorvalo', '--label', 'Ana Zorvalo',
                        '--archive', 'Parish of San Pedro', '--channel', 'email', *extra)
        self.assertEqual(code, 0)
        return out.strip()


class RequestsTest(LedgerDir):
    def test_ids_are_numbered_and_the_file_sits_beside_the_ledger(self):
        self.assertEqual([self.request(), self.request()], ['rq-1', 'rq-2'])
        self.assertTrue(os.path.exists(os.path.join(self.dir.name, 'requests.tsv')))

    def test_update_changes_the_latest_state_and_needs_an_existing_id(self):
        rid = self.request('--next-date', '2026-11-20', '--cost', '10', '--currency', 'eur')
        self.assertEqual(run(*self.base, 'request', 'update', rid, '--status', 'answered', '--cost', '12.50')[0], 0)
        out = run(*self.base, 'request', 'list')[1].splitlines()
        self.assertEqual(len(out), 1)
        row = dict(zip(L.REQUEST_COLUMNS, out[0].split('\t')))
        self.assertEqual((row['status'], row['cost'], row['currency'], row['next_date']),
                         ('answered', '12.50', 'EUR', '2026-11-20'))
        self.assertEqual(run(*self.base, 'request', 'update', 'rq-99', '--status', 'closed')[0], 2)

    def test_due_lists_open_requests_whose_date_has_come(self):
        a = self.request('--next-date', '2026-11-10')
        b = self.request('--next-date', '2026-11-30')
        c = self.request('--next-date', '2026-11-05')
        run(*self.base, 'request', 'update', c, '--status', 'closed')
        out = run(*self.base, 'request', 'due', '--on', '2026-11-15')[1]
        self.assertEqual([l.split('\t')[0] for l in out.splitlines()], [a])
        self.assertNotIn(b, out)

    def test_ics_has_one_event_per_pending_date(self):
        self.request('--next-date', '2026-11-10', '--thread', 'mail; reply, please', '--cost', '5', '--currency', 'EUR')
        closed = self.request('--next-date', '2026-11-12')
        run(*self.base, 'request', 'update', closed, '--status', 'refused')
        run(*self.base, 'add', '--person', 'Luis Gil', '--source', 'boe', '--query', 'edicto 1902', '--result', 'denied',
            '--next-date', '2026-12-01')
        run(*self.base, 'add', '--person', 'Luis Gil', '--source', 'boe', '--query', 'edicto 1903', '--result', 'hit')
        code, out = run(*self.base, 'due', '--ics')
        self.assertEqual(code, 0)
        self.assertTrue(out.endswith('\r\n'))
        lines = unfold(out)
        self.assertEqual((lines[0], lines[-2]), ('BEGIN:VCALENDAR', 'END:VCALENDAR'))
        self.assertEqual(lines.count('BEGIN:VEVENT'), 2)
        self.assertEqual(lines.count('END:VEVENT'), 2)
        self.assertIn('DTSTART;VALUE=DATE:20261110', lines)
        self.assertIn('DTEND;VALUE=DATE:20261111', lines)
        self.assertIn('UID:rq-1@gwt-ledger', lines)
        self.assertIn('DTSTART;VALUE=DATE:20261201', lines)
        self.assertTrue(any('mail\\; reply\\, please' in l for l in lines))  # escaped, RFC 5545 3.3.11
        self.assertTrue(all(len(l.encode('utf-8')) <= 75 for l in out.split('\r\n')))
        # --on bounds the export to that day.
        self.assertEqual(unfold(run(*self.base, 'due', '--ics', '--on', '2026-11-30')[1]).count('BEGIN:VEVENT'), 1)

    def test_long_lines_fold_without_splitting_a_character(self):
        line = 'DESCRIPTION:' + 'ñ' * 100
        folded = L.ics_fold(line)
        self.assertEqual(folded.replace('\r\n ', ''), line)
        self.assertTrue(all(len(part.encode('utf-8')) <= 75 for part in folded.split('\r\n')))

    def test_costs_total_per_payer_and_currency(self):
        self.request('--cost', '10', '--currency', 'EUR', '--payer', 'Zorvalo family')
        r = self.request('--cost', '4.50', '--currency', 'EUR', '--payer', 'Zorvalo family')
        self.request('--cost', '7', '--currency', 'USD', '--payer', 'Zorvalo family')
        self.request('--cost', '3', '--currency', 'EUR', '--payer', 'Gil family')
        self.request()  # no cost: not counted
        run(*self.base, 'request', 'update', r, '--cost', '5.50')
        out = run(*self.base, 'costs', '--by', 'payer')[1].splitlines()
        self.assertEqual(out, ['Gil family\tEUR\t3\t1', 'Zorvalo family\tEUR\t15.50\t2', 'Zorvalo family\tUSD\t7\t1'])

    def test_a_bad_cost_or_status_is_refused(self):
        for extra in (('--cost', 'ten'), ('--cost', '-3'), ('--status', 'lost'), ('--sent', '20/11/2026')):
            self.assertEqual(run(*self.base, 'request', 'add', '--person', 'x', '--archive', 'a', '--channel', 'post',
                                 *extra)[0], 2, extra)
        self.assertFalse(os.path.exists(os.path.join(self.dir.name, 'requests.tsv')))

    def test_hand_edits_never_crash_costs_or_the_calendar(self):
        rid = self.request('--cost', '1e3', '--currency', 'eur', '--next-date', '2030-01-01')
        with open(os.path.join(self.dir.name, 'requests.tsv'), encoding='utf-8') as f:
            self.assertIn('\t1000\t', f.read())  # 1e3 stored as 1000
        with open(os.path.join(self.dir.name, 'requests.tsv'), 'a', encoding='utf-8') as f:
            f.write('rq-9\tx\t\tArchive\temail\t\t\t2030-13-01\t12,50\tEUR\t\tsent\t\t2026-01-01\n')
        code, out = run(*self.base, 'costs')
        self.assertEqual((code, out), (0, '-\tEUR\t1000\t1\n'))
        code, out = run(*self.base, 'due', '--ics')
        self.assertEqual(code, 0)
        self.assertEqual(out.count('BEGIN:VEVENT'), 1)
        self.assertIn('UID:%s@gwt-ledger' % rid, out)

    def test_update_refuses_the_header_word_as_an_id(self):
        self.request()
        self.assertEqual(run(*self.base, 'request', 'update', 'id', '--status', 'closed')[0], 2)

class PrecheckTest(LedgerDir):
    """`request check`: was this mail already sent? Every address, subject and id here is invented."""
    TO = 'archivo@example.org'

    def sent_file(self, items):
        path = os.path.join(self.dir.name, 'sent.json')
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(items, f)
        return path

    def check(self, to, subject, *extra):
        return run(*self.base, 'request', 'check', '--to', to, '--subject', subject, *extra)

    def test_the_same_recipient_and_subject_is_a_duplicate_ignoring_re_fwd_case_and_accents(self):
        self.request('--to', 'Archivo <ARCHIVO@example.org>', '--subject', 'Solicitud de partida')
        code, out = self.check(self.TO, 'RE:  fwd: solicitud de PARTIDA')
        self.assertEqual(code, 1)
        self.assertEqual(out.split('\t')[:2], ['same', 'request rq-1'])
        self.assertEqual(self.check(self.TO, 'Solicitúd dé partida')[0], 1)

    def test_the_same_recipient_with_another_subject_is_listed_but_does_not_block(self):
        self.request('--to', self.TO, '--subject', 'Solicitud de partida')
        code, out = self.check(self.TO, 'Otra cosa')
        self.assertEqual((code, out.split('\t')[0]), (0, 'recipient'))

    def test_another_recipient_is_never_a_match(self):
        self.request('--to', self.TO, '--subject', 'Solicitud de partida')
        self.assertEqual(self.check('otro@example.org', 'Solicitud de partida'), (0, ''))
        self.assertEqual(self.check('archivo@example.org.es', 'Solicitud de partida'), (0, ''))

    def test_a_same_mail_is_reported_first_and_decides_the_exit_even_when_listed_after_another_subject(self):
        self.request('--to', 'x@example.org, ' + self.TO, '--subject', 'Otra cosa')
        self.request('--to', self.TO, '--subject', 'Solicitud')
        code, out = self.check(self.TO, 'Solicitud')
        self.assertEqual((code, [l.split('\t')[:2] for l in out.splitlines()]),
                         (1, [['same', 'request rq-2'], ['recipient', 'request rq-1']]))

    def test_a_closed_request_still_counts_as_already_sent(self):
        rid = self.request('--to', self.TO, '--subject', 'Solicitud')
        run(*self.base, 'request', 'update', rid, '--status', 'closed')
        self.assertEqual(self.check(self.TO, 'Solicitud')[0], 1)

    def test_sent_mail_from_the_mailbox_export_is_searched_as_a_list_or_as_lines(self):
        items = [{'id': 'm1', 'to': ['x@example.org', self.TO], 'subject': 'Re: Solicitud', 'date': '2026-01-02'},
                 {'id': 'm2', 'to': 'y@example.org', 'subject': 'Solicitud', 'date': '2026-01-03'}]
        code, out = self.check(self.TO, 'Solicitud', '--sent-json', self.sent_file(items))
        self.assertEqual((code, out.split('\t')[:3]), (1, ['same', 'gmail m1', '2026-01-02']))
        self.assertEqual(out.count('\n'), 1)
        lines = os.path.join(self.dir.name, 'lines.jsonl')
        with open(lines, 'w', encoding='utf-8') as f:
            f.write('\n'.join(json.dumps(i) for i in items) + '\n')
        self.assertEqual(self.check('y@example.org', 'Solicitud', '--sent-json', lines)[0], 1)

    def test_the_sent_mail_sheet_exported_as_csv_or_tsv_is_searched_by_its_spanish_headers(self):
        head = 'fecha,destino,asunto,id_gmail,cuenta_origen\n'
        row = '2026-01-05,"Archivo <archivo@example.org>",Re: Solicitud,g1,cuenta@example.org\n'
        csv_path = os.path.join(self.dir.name, 'envios.csv')
        with open(csv_path, 'w', encoding='utf-8') as f:
            f.write(head + row + '\n')
        code, out = self.check(self.TO, 'Solicitud', '--sent-json', csv_path)
        self.assertEqual((code, out.split('\t')[:3]), (1, ['same', 'gmail g1', '2026-01-05']))
        tsv_path = os.path.join(self.dir.name, 'envios.tsv')
        with open(tsv_path, 'w', encoding='utf-8') as f:
            f.write('asunto\tdestino\nOtra\tarchivo@example.org\n')
        self.assertEqual(self.check(self.TO, 'Otra', '--sent-json', tsv_path)[0], 1)
        with open(tsv_path, 'w', encoding='utf-8') as f:
            f.write('fecha\tnotas\n2026-01-01\tx\n')
        self.assertEqual(self.check(self.TO, 'Otra', '--sent-json', tsv_path)[0], 2)  # no destino column

    def test_an_unreadable_export_is_an_error_never_nothing_sent(self):
        self.assertEqual(self.check(self.TO, 'x', '--sent-json', os.path.join(self.dir.name, 'missing.json'))[0], 2)
        bad = os.path.join(self.dir.name, 'bad.json')
        with open(bad, 'w', encoding='utf-8') as f:
            f.write('["not an object"]')
        self.assertEqual(self.check(self.TO, 'x', '--sent-json', bad)[0], 2)

    def test_remind_in_sets_the_chase_date_from_the_sent_date_unless_one_is_given(self):
        self.request('--sent', '2026-12-04', '--remind-in', '30')
        self.request('--sent', '2026-12-04', '--remind-in', '30', '--next-date', '2027-01-01')
        rows = [l.split('\t') for l in run(*self.base, 'request', 'list')[1].splitlines()]
        self.assertEqual([r[7] for r in rows], ['2027-01-03', '2027-01-01'])
        self.assertEqual(run(*self.base, 'request', 'add', '--person', 'A', '--archive', 'B', '--channel', 'email',
                             '--remind-in', '0')[0], 2)

    def test_a_file_written_before_the_new_columns_keeps_its_rows_when_one_is_added(self):
        path = os.path.join(self.dir.name, 'requests.tsv')
        old = [c for c in L.REQUEST_COLUMNS if c not in ('recipient', 'subject')]
        with open(path, 'w', encoding='utf-8') as f:
            f.write('\t'.join(old) + '\n' + '\t'.join(['rq-1', 'ana', '', 'Parish', 'email', 'mail 1', '2026-01-01',
                                                         '', '', '', '', 'sent', 'old', '2026-01-01']) + '\n')
        self.assertEqual(self.request('--to', self.TO, '--subject', 'Nueva'), 'rq-2')
        rows = [dict(zip(L.REQUEST_COLUMNS, l.split('\t'))) for l in run(*self.base, 'request', 'list')[1].splitlines()]
        self.assertEqual([(r['id'], r['thread'], r['note'], r['recipient']) for r in rows],
                         [('rq-1', 'mail 1', 'old', ''), ('rq-2', '', '', self.TO)])


if __name__ == '__main__':
    unittest.main()
