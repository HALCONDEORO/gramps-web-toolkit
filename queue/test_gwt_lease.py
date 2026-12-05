import argparse, contextlib, io, json, tempfile
import gwt_lease as L

NOW = 1_700_000_000


def mk(dir, cmd, lane='a', priority='direct', task='', minutes=5):
    return argparse.Namespace(dir=dir, cmd=cmd, lane=lane, priority=priority, task=task, minutes=minutes,
                              json=False)


def request(args, now=NOW):
    with contextlib.redirect_stdout(io.StringIO()):
        return L.cmd_request(args, now)


def check(args, now=NOW):
    with contextlib.redirect_stdout(io.StringIO()):
        return L.cmd_check(args, now)


def run(cmd, args, now=NOW):
    with contextlib.redirect_stdout(io.StringIO()):
        return getattr(L, 'cmd_' + cmd)(args, now)


def state_of(args):
    with open(L.state_path(args), encoding='utf-8') as f:
        return json.load(f)


def fill(dir, priorities, now=NOW):
    for n, prio in enumerate(priorities):
        assert request(mk(dir, 'request', lane=f'lane{n}', priority=prio), now) == 0


def test_five_seats_then_the_pool_is_full():
    dir = tempfile.mkdtemp()
    fill(dir, ['direct'] * 5)
    assert request(mk(dir, 'request', lane='late'), NOW) == 4


def test_a_waiting_lane_gets_the_seat_that_frees():
    dir = tempfile.mkdtemp()
    fill(dir, ['direct'] * 5)
    assert request(mk(dir, 'request', lane='w'), NOW) == 4
    run('release', mk(dir, 'release', lane='lane2'), NOW)
    assert check(mk(dir, 'check', lane='w'), NOW + 1) == 0


def test_a_higher_priority_request_marks_the_lowest_seat_to_yield():
    dir = tempfile.mkdtemp()
    fill(dir, ['collateral', 'sweep', 'blocked', 'sweep', 'collateral'])
    assert request(mk(dir, 'request', lane='boss'), NOW) == 4
    seats = state_of(mk(dir, 'status'))['seats']
    marked = [lane for lane, s in seats.items() if s['yield']]
    assert marked == ['lane1']  # the oldest sweep seat
    assert check(mk(dir, 'check', lane='lane1'), NOW + 1) == 5
    assert check(mk(dir, 'check', lane='lane2'), NOW + 1) == 0


def test_a_sweep_request_never_marks_a_yield():
    dir = tempfile.mkdtemp()
    fill(dir, ['sweep'] * 5)
    assert request(mk(dir, 'request', lane='more-sweep', priority='sweep'), NOW) == 4
    assert not any(s['yield'] for s in state_of(mk(dir, 'status'))['seats'].values())


def test_nothing_yields_to_an_equal_or_lower_priority():
    dir = tempfile.mkdtemp()
    fill(dir, ['direct'] * 5)
    assert request(mk(dir, 'request', lane='boss2', priority='blocked'), NOW) == 4
    assert not any(s['yield'] for s in state_of(mk(dir, 'status'))['seats'].values())


def test_a_seat_past_its_ten_minutes_frees_the_pool():
    dir = tempfile.mkdtemp()
    fill(dir, ['direct'] * 5)
    assert request(mk(dir, 'request', lane='late'), NOW + 601) == 0


def test_a_seat_still_inside_its_turn_keeps_the_pool_full():
    dir = tempfile.mkdtemp()
    fill(dir, ['direct'] * 5)
    assert request(mk(dir, 'request', lane='late'), NOW + 599) == 4


def test_a_stale_waiter_is_dropped():
    dir = tempfile.mkdtemp()
    fill(dir, ['direct'] * 5)
    request(mk(dir, 'request', lane='w'), NOW)
    assert len(state_of(mk(dir, 'status'))['waiters']) == 1
    request(mk(dir, 'request', lane='other'), NOW + 301)
    assert 'w' not in state_of(mk(dir, 'status'))['waiters']


def test_a_waiter_still_fresh_is_kept():
    dir = tempfile.mkdtemp()
    fill(dir, ['direct'] * 5)
    request(mk(dir, 'request', lane='w'), NOW)
    request(mk(dir, 'request', lane='other'), NOW + 299)
    assert 'w' in state_of(mk(dir, 'status'))['waiters']


def test_pause_refuses_requests_and_resume_clears():
    dir = tempfile.mkdtemp()
    run('pause', mk(dir, 'pause', minutes=10), NOW)
    assert request(mk(dir, 'request'), NOW + 1) == 3
    run('resume', mk(dir, 'resume'), NOW + 2)
    assert request(mk(dir, 'request'), NOW + 3) == 0


def test_a_pause_that_ended_lets_requests_through():
    dir = tempfile.mkdtemp()
    run('pause', mk(dir, 'pause', minutes=10), NOW)
    assert request(mk(dir, 'request'), NOW + 601) == 0


def test_a_shorter_pause_never_shortens_a_longer_one():
    dir = tempfile.mkdtemp()
    run('pause', mk(dir, 'pause', minutes=10), NOW)
    run('pause', mk(dir, 'pause', minutes=5), NOW + 1)
    assert state_of(mk(dir, 'status'))['pause_until'] == NOW + 600


def test_check_without_a_seat_or_a_wait_says_wait():
    assert check(mk(tempfile.mkdtemp(), 'check', lane='nobody'), NOW) == 4


def test_release_without_a_seat_is_a_noop():
    assert run('release', mk(tempfile.mkdtemp(), 'release', lane='nobody'), NOW) == 0


def test_a_bad_priority_is_refused():
    try:
        L.main(['--dir', tempfile.mkdtemp(), 'request', '--lane', 'a', '--priority', 'urgente'])
        raised = False
    except SystemExit as e:
        raised = e.code == 2
    assert raised


def test_status_lists_seats_and_waiters():
    dir = tempfile.mkdtemp()
    fill(dir, ['direct', 'blocked', 'direct', 'blocked', 'direct'])
    request(mk(dir, 'request', lane='w'), NOW)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        assert L.cmd_status(mk(dir, 'status'), NOW + 5) == 0
    text = out.getvalue()
    assert 'seats 5/5' in text and 'waiters 1' in text and 'lane0 direct' in text


def test_a_seat_at_the_exact_end_of_its_turn_frees_the_pool():
    dir = tempfile.mkdtemp()
    fill(dir, ['direct'] * 5)
    assert request(mk(dir, 'request', lane='late'), NOW + 600) == 0


def test_a_waiter_exactly_five_minutes_old_is_dead():
    dir = tempfile.mkdtemp()
    fill(dir, ['direct'] * 5)
    request(mk(dir, 'request', lane='w'), NOW)
    request(mk(dir, 'request', lane='other'), NOW + 300)
    assert 'w' not in state_of(mk(dir, 'status'))['waiters']


def test_a_pause_ending_exactly_now_lets_requests_through():
    dir = tempfile.mkdtemp()
    run('pause', mk(dir, 'pause', minutes=10), NOW)
    assert request(mk(dir, 'request'), NOW + 600) == 0


def test_a_collateral_request_marks_a_sweep_seat_to_yield():
    dir = tempfile.mkdtemp()
    fill(dir, ['sweep'] * 5)
    assert request(mk(dir, 'request', lane='c', priority='collateral'), NOW) == 4
    assert any(s['yield'] for s in state_of(mk(dir, 'status'))['seats'].values())


def test_an_equal_priority_never_marks_a_yield():
    dir = tempfile.mkdtemp()
    fill(dir, ['direct'] * 5)
    assert request(mk(dir, 'request', lane='twin', priority='direct'), NOW) == 4
    assert not any(s['yield'] for s in state_of(mk(dir, 'status'))['seats'].values())
