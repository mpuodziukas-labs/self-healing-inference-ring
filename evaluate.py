"""Run each failure class without the fix, then with it. Prints the table the README embeds."""
import asyncio, json, os, pathlib, sys, tempfile, threading
HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE))
from healring import election, heavylock, poison, probe, ring

OK = [sys.executable, "-c", "pass"]
SWEEP_N, SWEEP_SEED = 200, 20261006


def poison_row():
    stream = [json.dumps(m).encode() for m in ({"sender": "a", "kind": "k", "id": 1}, {"sender": "mini", "kind": "k"},
                                               {"sender": "a", "kind": "k", "id": 2})]

    async def feed():
        for s in stream:
            yield s

    def run(loop):
        got, log = [], []
        async def h(m): got.append(m["id"])
        async def go(): await loop(feed(), h, log.append)
        try:
            asyncio.run(go())
            state = "alive"
        except poison.ValidationError:
            state = "loop died"
        return f"{len(got)}/2 good delivered, {state}", len(log)
    a, _ = run(poison.recv_loop_naive)
    b, dropped = run(poison.recv_loop)
    return "poison message", a, f"{b}, {dropped} dropped and logged"


def collide(fn, d):
    srv = probe.OneRequestServer(delay=0.1)
    out = []
    t = threading.Thread(target=lambda: out.append(fn(srv, d)))
    t.start(); srv.entered.wait(5)
    out.append(fn(srv, d)); t.join()
    return sorted(out), srv.requests


def probe_row():
    with tempfile.TemporaryDirectory() as d:
        a, na = collide(lambda s, d: probe.probe_naive(s), d)
        b, nb = collide(lambda s, d: probe.probe(s, "A", f"{d}/l", f"{d}/r", wait=5), d)
    return "probe collision", f"{'+'.join(a)}, {na} requests", f"{'+'.join(b)}, {nb} request"


def unlocked_peak():
    """Without a lock, two jobs started together overlap. Measure the peak."""
    live, peak, mu, both = 0, 0, threading.Lock(), threading.Barrier(2)
    def job():
        nonlocal live, peak
        with mu:
            live += 1; peak = max(peak, live)
        both.wait(5)
        with mu:
            live -= 1
    ts = [threading.Thread(target=job) for _ in range(2)]
    [t.start() for t in ts]; [t.join() for t in ts]
    return peak


def heavy_row():
    with tempfile.TemporaryDirectory() as d:
        lock = f"{d}/lock"
        os.mkdir(lock); open(f"{lock}/pid", "w").write(str(os.getpid()))
        busy = heavylock.heavy_run(OK, lock, wait=0.05, poll=0.01, load_fn=lambda: 0)
        os.unlink(f"{lock}/pid"); os.rmdir(lock)
        run = heavylock.heavy_run(OK, lock, load_fn=lambda: 0)
    return "two heavy jobs", f"{unlocked_peak()} run at once", f"1 runs, the other exits {busy}; free lock runs rc {run}"


def election_row():
    cases = {"restart_then_election.log": "GREEN", "lone_election.log": "RED", "empty.log": "RED"}
    def score(fn):
        return sum(fn((HERE / "tests/fixtures" / n).read_text().splitlines())[0] == w for n, w in cases.items())
    return "unprompted election", f"{score(election.scan_naive)}/3 fixtures right", f"{score(election.scan)}/3 fixtures right"


def results():
    rows = [poison_row(), probe_row(), heavy_row(), election_row()]
    out = ["| failure class | without the fix | with the fix |", "|---|---|---|"]
    out += [f"| {a} | {b} | {c} |" for a, b, c in rows]
    out += ["", f"Random injection, {SWEEP_N} runs per class (random sizes and orders, seed {SWEEP_SEED}), correct responses out of {SWEEP_N}.", "",
            "| class | without the fix | with the fix |", "|---|---|---|"]
    before, after = ring.sweep(SWEEP_N, SWEEP_SEED, False), ring.sweep(SWEEP_N, SWEEP_SEED, True)
    out += [f"| {k} | {before[k]}/{SWEEP_N} | {after[k]}/{SWEEP_N} |" for k in ring.CLASSES]
    return "\n".join(out)


if __name__ == "__main__":
    print(results())
