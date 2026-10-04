"""Class 2: probers that share a one-request server must not collide."""
import json, os, threading, time


class Busy(Exception):
    pass


class ProbeLock:
    """mkdir mutex. The dir holds pid, who and ts files. A lock older than `stale` seconds is taken over."""

    def __init__(self, path, stale=180, wait=60, clock=time.time, sleep=time.sleep, poll=0.02):
        self.path, self.stale, self.wait, self.clock, self.sleep, self.poll = path, stale, wait, clock, sleep, poll

    def _age(self):
        try:
            return self.clock() - float(open(os.path.join(self.path, "ts")).read())
        except (OSError, ValueError):
            try:
                return self.clock() - os.stat(self.path).st_mtime   # mkdir done, ts not yet written
            except OSError:
                return 0.0

    def _break(self):
        for f in ("pid", "who", "ts"):
            try:
                os.unlink(os.path.join(self.path, f))
            except OSError:
                pass
        try:
            os.rmdir(self.path)
        except OSError:
            pass

    def acquire(self):
        deadline = self.clock() + self.wait
        while True:
            try:
                os.mkdir(self.path)
                for name, val in (("pid", os.getpid()), ("who", "probe"), ("ts", self.clock())):
                    open(os.path.join(self.path, name), "w").write(str(val))
                return True
            except FileExistsError:
                if self._age() > self.stale:
                    self._break()
                    continue
                if self.clock() >= deadline:
                    return False
                self.sleep(self.poll)

    def release(self):
        self._break()


def write_receipt(path, ok, ident, ts):
    tmp = f"{path}.{os.getpid()}.tmp"
    open(tmp, "w").write(json.dumps({"ok": ok, "ident": ident, "ts": ts}))
    os.replace(tmp, path)


def read_receipt(path):
    try:
        rec = json.loads(open(path).read())
        return rec if isinstance(rec, dict) else None
    except (OSError, ValueError):
        return None


def trusted(rec, now, max_age, ident):
    """A receipt counts only when it is fresh, ok and matched to this ident."""
    if not rec or rec.get("ok") is not True or rec.get("ident") != ident:
        return False
    try:
        age = now - float(rec["ts"])
    except (KeyError, TypeError, ValueError):
        return False
    return 0 <= age <= max_age


class OneRequestServer:
    """Answers one request at a time. A request that arrives while another is in flight gets an empty reply."""

    def __init__(self, reply="pong", delay=0.0):
        self.reply, self.delay, self.requests = reply, delay, 0
        self._busy = threading.Lock()
        self.entered = threading.Event()

    def request(self):
        self.requests += 1
        if not self._busy.acquire(blocking=False):
            return ""
        try:
            self.entered.set()
            time.sleep(self.delay)
            return self.reply
        finally:
            self._busy.release()


def probe_naive(server):
    """The bug: every prober sends its own request, so concurrent probers collide."""
    return "GREEN" if server.request() else "RED"


def probe(server, ident, lock_path, receipt_path, max_age=30, wait=60, clock=time.time):
    if trusted(read_receipt(receipt_path), clock(), max_age, ident):
        return "GREEN"
    lock = ProbeLock(lock_path, wait=wait, clock=clock)
    if not lock.acquire():
        return "BUSY"                                   # busy is never RED
    try:
        if trusted(read_receipt(receipt_path), clock(), max_age, ident):
            return "GREEN"                              # the holder just probed for us
        ok = bool(server.request())
        write_receipt(receipt_path, ok, ident, clock())
        return "GREEN" if ok else "RED"
    finally:
        lock.release()
