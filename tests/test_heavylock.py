import os, subprocess, sys
import pytest
from healring.heavylock import EX_TEMPFAIL, heavy_run

OK = [sys.executable, "-c", "pass"]


class Clock:
    def __init__(self): self.t = 0.0
    def __call__(self): return self.t
    def sleep(self, s): self.t += s


@pytest.fixture
def lock(tmp_path):
    return str(tmp_path / "heavy.lock.d")


def hold(lock, pid):
    os.mkdir(lock)
    open(os.path.join(lock, "pid"), "w").write(str(pid))


def dead_pid():
    p = subprocess.Popen(OK); p.wait()
    return p.pid


def test_busy_lock_waits_then_exits_75(lock):
    hold(lock, os.getpid())                      # a live holder
    c = Clock()
    rc = heavy_run(OK, lock, wait=5, clock=c, sleep=c.sleep, load_fn=lambda: 0)
    assert rc == EX_TEMPFAIL == 75
    assert c.t >= 5                              # it really waited
    assert os.path.exists(lock)                  # and left the holder's lock alone


def test_dead_pid_lock_is_taken_over_and_command_runs(lock, tmp_path):
    hold(lock, dead_pid())
    marker = tmp_path / "ran"
    rc = heavy_run([sys.executable, "-c", f"open({str(marker)!r},'w')"], lock, wait=1, load_fn=lambda: 0)
    assert rc == 0 and marker.exists()


def test_unreadable_pid_is_treated_as_held(lock):
    os.mkdir(lock)
    c = Clock()
    assert heavy_run(OK, lock, wait=2, clock=c, sleep=c.sleep, load_fn=lambda: 0) == 75


def test_lock_released_after_success_and_after_failure(lock):
    assert heavy_run(OK, lock, load_fn=lambda: 0) == 0 and not os.path.exists(lock)
    assert heavy_run([sys.executable, "-c", "raise SystemExit(3)"], lock, load_fn=lambda: 0) == 3
    assert not os.path.exists(lock)
    assert heavy_run(["/nonexistent-cmd-xyz"], lock, load_fn=lambda: 0) == 127
    assert not os.path.exists(lock)


def test_high_load_waits_then_runs_when_it_drops(lock, tmp_path):
    loads = iter([9.0, 9.0, 0.5]); c = Clock()
    rc = heavy_run(OK, lock, wait=60, max_load=4.0, clock=c, sleep=c.sleep, load_fn=lambda: next(loads))
    assert rc == 0 and c.t > 0


def test_load_that_never_drops_exits_75_without_running(lock, tmp_path):
    marker = tmp_path / "ran"; c = Clock()
    rc = heavy_run([sys.executable, "-c", f"open({str(marker)!r},'w')"], lock, wait=10, max_load=4.0,
                   clock=c, sleep=c.sleep, load_fn=lambda: 9.0)
    assert rc == 75 and not marker.exists() and not os.path.exists(lock)
