import os, threading, time
import pytest
from healring.probe import ProbeLock, OneRequestServer, probe, probe_naive, read_receipt, trusted, write_receipt

NOW = 1000.0


@pytest.fixture
def paths(tmp_path):
    return str(tmp_path / "probe.lock.d"), str(tmp_path / "receipt.json")


def test_fresh_ok_ident_matched_receipt_means_zero_requests(paths):
    lock, rcpt = paths
    write_receipt(rcpt, ok=True, ident="ring-A", ts=NOW - 5)
    srv = OneRequestServer()
    assert probe(srv, "ring-A", lock, rcpt, clock=lambda: NOW) == "GREEN"
    assert srv.requests == 0


def test_negative_receipt_is_never_trusted(paths):
    lock, rcpt = paths
    write_receipt(rcpt, ok=False, ident="ring-A", ts=NOW - 1)
    srv = OneRequestServer()
    assert probe(srv, "ring-A", lock, rcpt, clock=lambda: NOW) == "GREEN"
    assert srv.requests == 1


def test_stale_receipt_is_not_trusted(paths):
    lock, rcpt = paths
    write_receipt(rcpt, ok=True, ident="ring-A", ts=NOW - 31)
    assert not trusted(read_receipt(rcpt), NOW, 30, "ring-A")


def test_receipt_from_the_future_is_not_trusted(paths):
    lock, rcpt = paths
    write_receipt(rcpt, ok=True, ident="ring-A", ts=NOW + 500)
    assert not trusted(read_receipt(rcpt), NOW, 30, "ring-A")


def test_ident_mismatch_is_not_trusted(paths):
    lock, rcpt = paths
    write_receipt(rcpt, ok=True, ident="ring-B", ts=NOW - 1)
    assert not trusted(read_receipt(rcpt), NOW, 30, "ring-A")


def test_garbage_or_missing_receipt_is_not_trusted(paths):
    lock, rcpt = paths
    assert not trusted(read_receipt(rcpt), NOW, 30, "ring-A")
    open(rcpt, "w").write("{not json")
    assert not trusted(read_receipt(rcpt), NOW, 30, "ring-A")


def test_failed_probe_writes_a_negative_receipt_and_is_red(paths):
    lock, rcpt = paths
    srv = OneRequestServer(reply="")
    assert probe(srv, "ring-A", lock, rcpt, clock=lambda: NOW) == "RED"
    assert read_receipt(rcpt)["ok"] is False
    assert srv.requests == 1


def test_lock_is_released_after_probe(paths):
    lock, rcpt = paths
    probe(OneRequestServer(), "ring-A", lock, rcpt)
    assert not os.path.exists(lock)


def test_held_lock_means_busy_never_red(paths):
    lock, rcpt = paths
    held = ProbeLock(lock)
    assert held.acquire()
    srv = OneRequestServer()
    assert probe(srv, "ring-A", lock, rcpt, wait=0.1) == "BUSY"
    assert srv.requests == 0


def test_stale_lock_is_taken_over(paths):
    lock, rcpt = paths
    old = ProbeLock(lock, clock=lambda: 0.0)       # taken at t=0
    assert old.acquire()
    new = ProbeLock(lock, stale=180, wait=0, clock=lambda: 181.0)
    assert new.acquire()


def test_lock_just_inside_stale_age_is_kept(paths):
    lock, rcpt = paths
    assert ProbeLock(lock, clock=lambda: 0.0).acquire()
    assert not ProbeLock(lock, stale=180, wait=0, clock=lambda: 179.0).acquire()


def collide(fn, lock, rcpt):
    srv = OneRequestServer(delay=0.15)
    out = {}
    def a():
        out["a"] = fn(srv, "ring-A", lock, rcpt)
    t = threading.Thread(target=a); t.start()
    assert srv.entered.wait(5)                  # A is now inside the server
    out["b"] = fn(srv, "ring-A", lock, rcpt)
    t.join()
    return out, srv


def test_naive_probers_collide_and_one_reads_an_empty_reply(paths):
    lock, rcpt = paths
    out, srv = collide(lambda s, i, l, r: probe_naive(s), lock, rcpt)
    assert sorted(out.values()) == ["GREEN", "RED"]


def test_mutex_and_receipt_remove_the_collision_and_the_extra_request(paths):
    lock, rcpt = paths
    out, srv = collide(lambda s, i, l, r: probe(s, i, l, r, wait=5), lock, rcpt)
    assert out == {"a": "GREEN", "b": "GREEN"}
    assert srv.requests == 1
