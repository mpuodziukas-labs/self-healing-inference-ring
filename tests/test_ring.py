import random
import pytest
from healring import ring
from healring.ring import Healer, Ring, Row, RED, GREEN, UNKNOWN, BUSY, SHELL, PROD

SEEDS = range(25)


def rng(i):
    return random.Random(i)


@pytest.mark.parametrize("name", sorted(ring.CLASSES))
def test_fixed_healer_gives_the_correct_response(name):
    assert all(ring.CLASSES[name](Healer(True), rng(i)) for i in SEEDS)


@pytest.mark.parametrize("name", sorted(ring.CLASSES))
def test_unfixed_healer_breaks_the_oracle(name):
    """Not vacuous: the oracle of every class fails on the healer as it was before the fix."""
    assert not any(ring.CLASSES[name](Healer(False), rng(i)) for i in SEEDS)


def test_c1_master_restarts_within_bound_loses_nothing_never_reboots():
    r = Ring()
    Healer().gossip(r, [(1, True), (2, False), (3, True)])
    assert r.master_up and 0 < r.master_down_s <= ring.RESTART_BOUND_S
    assert r.done == [1, 3] and r.reboots == 0


def test_c2_second_probe_is_busy_not_red_not_green():
    h, r = Healer(), Ring()
    a, b = h.probe_begin(r), h.probe_begin(r)
    assert h.probe_end(r, b) == BUSY and h.probe_end(r, a) == GREEN and r.gpu_users == 0


def test_c3_second_heavy_job_waits_and_lock_frees():
    h, r = Healer(), Ring()
    assert [h.heavy_begin(r), h.heavy_begin(r)] == [ring.RUN, BUSY] and r.elections == 0
    h.heavy_end(r)
    assert h.heavy_begin(r) == ring.RUN


def test_c4_backoff_then_owner_action_and_no_more_placements():
    h, r = Healer(), Ring()
    r.place_ok = False
    for t in range(100):
        h.tick(r, t)
    assert r.placements == [0, 2, 6] and len(r.owner) == 1


def test_c5_link_down_is_red_with_cause_and_one_owner_action():
    h, r = Healer(), Ring()
    r.link = False
    for t in range(10):
        h.tick(r, t)
    assert r.mode == "two-node" and len(r.owner) == 1
    assert [(x.verdict, x.cause) for x in r.ledger] == [(RED, "link down")]


def test_c6_wedge_parks_worker_with_zero_placements():
    h, r = Healer(), Ring()
    r.worker = "wedged"
    for t in range(40):
        h.tick(r, t)
    assert r.parked and r.placements == [] and len(r.owner) == 1


def test_c7_shell_verdict_alone_is_unknown_never_green():
    h = Healer()
    assert h.judge([Row(GREEN, "", SHELL)]) == UNKNOWN
    assert h.judge([Row(GREEN, "", SHELL), Row(RED, "worker wedged", PROD)]) == RED
    assert h.judge([]) == UNKNOWN


def test_c8_unknown_never_counts_toward_failures_or_streak():
    h = Healer()
    for reply in ("pong", None, "pong", None, None):
        h.record(h.classify(reply))
    assert (h.failures, h.streak) == (0, 2)
    h.record(h.classify("error"))
    assert (h.failures, h.streak) == (1, 0)


def test_c9_lint_catches_a_causeless_red_and_an_empty_ledger():
    assert ring.lint([Row(RED, "", PROD)]) == ["row 0: RED without a cause"]
    assert ring.lint([Row(RED, "  ", PROD)]) != []
    assert ring.lint([]) == ["empty ledger"]
    assert ring.lint([Row(UNKNOWN, "", PROD), Row(RED, "link down", PROD)]) == []


def test_sweep_is_seed_deterministic_and_fixed_recovers_every_injection():
    assert ring.sweep(30, 1, True) == ring.sweep(30, 1, True)
    assert ring.sweep(30, 1, True) == {name: 30 for name in ring.CLASSES}
    assert all(v == 0 for v in ring.sweep(30, 1, False).values())
