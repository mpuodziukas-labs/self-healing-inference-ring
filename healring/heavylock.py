"""Class 3: one heavy job at a time: machine-wide lock, stale takeover, load wait, exit 75 when busy."""
import os, subprocess, time

EX_TEMPFAIL = 75


def pid_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _holder_dead(lock):
    try:
        pid = int(open(os.path.join(lock, "pid")).read())
    except (OSError, ValueError):
        return False                                    # unreadable pid: assume held, never steal
    return not pid_alive(pid)


def _release(lock):
    try:
        os.unlink(os.path.join(lock, "pid"))
    except OSError:
        pass
    try:
        os.rmdir(lock)
    except OSError:
        pass


def heavy_run(argv, lock, wait=300, max_load=None, clock=time.time, sleep=time.sleep,
              load_fn=lambda: os.getloadavg()[0], poll=1.0):
    deadline = clock() + wait
    while True:
        try:
            os.mkdir(lock)
            open(os.path.join(lock, "pid"), "w").write(str(os.getpid()))
            break
        except FileExistsError:
            if _holder_dead(lock):
                _release(lock)
                continue
            if clock() >= deadline:
                return EX_TEMPFAIL
            sleep(poll)
    try:
        while max_load is not None and load_fn() >= max_load:
            if clock() >= deadline:
                return EX_TEMPFAIL
            sleep(poll)
        try:
            return subprocess.run(argv).returncode
        except OSError:
            return 127
    finally:
        _release(lock)
