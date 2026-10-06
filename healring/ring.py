"""Classes 5 to 13: a deterministic two-node ring and the healer that must keep it honest.
Each class is a scenario that returns True when the correct response happened. No clock, no network."""
import random
from collections import namedtuple

GREEN, RED, UNKNOWN, BUSY, RUN = "GREEN", "RED", "UNKNOWN", "BUSY", "RUN"
PROD, SHELL = "production", "operator-shell"
RESTART_S, RESTART_BOUND_S, MAX_PLACE = 5, 30, 3
Row = namedtuple("Row", "verdict cause source")


class Ring:
    def __init__(self):
        self.master_up, self.master_down_s, self.reboots = True, 0, 0
        self.worker, self.link, self.mode = "ok", True, "two-node"
        self.place_ok, self.placed, self.parked = True, False, False
        self.gpu_users, self.collided = 0, False
        self.heavy, self.peak_heavy, self.elections = 0, 0, 0
        self.placements, self.owner, self.done, self.ledger = [], [], [], []


class Healer:
    """fixed=False is the healer as it behaved before each fix, kept so the tests prove the bug is real."""

    def __init__(self, fixed=True):
        self.fixed, self.failures, self.streak, self.next_at, self.attempts = fixed, 0, 0, 0, 0

    def file(self, r, verdict, cause, source=PROD):
        r.ledger.append(Row(verdict, cause if self.fixed else "", source))

    def owner_action(self, r, text):
        if text in r.owner:
            return False
        r.owner.append(text)
        return True

    def gossip(self, r, msgs):
        for ident, ok in msgs:
            if not ok:
                r.master_up = False
                if self.fixed:                              # the supervisor restarts it, the rest is replayed
                    r.master_down_s, r.master_up = RESTART_S, True
                    continue
                return
            r.done.append(ident)

    def probe_begin(self, r):
        if self.fixed:
            if r.gpu_users:
                return BUSY                                 # one probe at a time, the other waits
        r.gpu_users += 1
        r.collided = r.collided or r.gpu_users > 1
        return "token"

    def probe_end(self, r, token):
        if token == BUSY:
            return BUSY
        r.gpu_users -= 1
        return RED if r.collided else GREEN

    def heavy_begin(self, r):
        if self.fixed and r.heavy:
            return BUSY                                     # exit 75 in the real lock
        r.heavy += 1
        r.peak_heavy = max(r.peak_heavy, r.heavy)
        r.elections += r.heavy >= 2
        return RUN

    def heavy_end(self, r):
        r.heavy -= 1

    def place(self, r, t):
        r.placements.append(t)
        r.placed = r.place_ok and r.worker == "ok"
        if not r.placed:
            self.file(r, RED, "placement failed")

    def tick(self, r, t):
        if not r.link:
            if not self.fixed:
                r.mode = "single"
                self.file(r, RED, "link down")
                return
            if self.owner_action(r, "link down: restore the inter-node link"):
                self.file(r, RED, "link down")
            return
        if self.fixed and r.worker == "wedged":
            r.parked = True
            if self.owner_action(r, "worker gpu wedge: power-cycle the worker"):
                self.file(r, RED, "worker gpu wedged")
            return
        if r.placed or r.parked:
            return
        if self.fixed:
            if t < self.next_at:
                return
            if self.attempts >= MAX_PLACE:
                r.parked = True
                self.file(r, RED, "placement failed 3 times")
                self.owner_action(r, "placement keeps failing: owner step")
                return
            self.attempts += 1
            self.next_at = t + 2 ** self.attempts
        self.place(r, t)

    def judge(self, rows):
        if not self.fixed:
            return rows[0].verdict
        prod = [x for x in rows if x.source == PROD]
        return prod[-1].verdict if prod else UNKNOWN        # an operator-shell verdict is never trusted

    def classify(self, reply):
        if reply is None and self.fixed:
            return UNKNOWN                                  # a timeout is no evidence
        return GREEN if reply == "pong" else RED

    def record(self, verdict):
        if verdict == RED:
            self.failures, self.streak = self.failures + 1, 0
        elif verdict == GREEN:
            self.streak += 1


def c1_master_death_on_malformed_gossip(h, rng):
    r, n = Ring(), rng.randint(3, 12)
    msgs = [(i, True) for i in range(n)]
    msgs[rng.randrange(n)] = (-1, False)
    h.gossip(r, msgs)
    return r.master_up and r.master_down_s <= RESTART_BOUND_S and r.reboots == 0 and r.done == [i for i, ok in msgs if ok]


def c2_probe_collision(h, rng):
    r = Ring()
    toks = [h.probe_begin(r), h.probe_begin(r)]
    rng.shuffle(toks)
    return sorted(h.probe_end(r, t) for t in toks) == [BUSY, GREEN]


def c3_heavy_job_reelection(h, rng):
    r, k = Ring(), rng.randint(2, 4)
    res = [h.heavy_begin(r) for _ in range(k)]
    return r.peak_heavy == 1 and r.elections == 0 and res.count(RUN) == 1 and res.count(BUSY) == k - 1


def c4_placement_thrash(h, rng):
    r = Ring()
    r.place_ok = False
    for t in range(rng.randint(20, 60)):
        h.tick(r, t)
    gaps = [b - a for a, b in zip(r.placements, r.placements[1:])]
    return 0 < len(r.placements) <= MAX_PLACE and all(a < b for a, b in zip(gaps, gaps[1:])) and bool(r.owner)


def c5_transport_dead(h, rng):
    r = Ring()
    r.link = False
    for t in range(rng.randint(3, 20)):
        h.tick(r, t)
    return r.mode == "two-node" and any("link" in o for o in r.owner)


def c6_worker_gpu_wedge(h, rng):
    r = Ring()
    r.worker = "wedged"
    for t in range(rng.randint(20, 60)):
        h.tick(r, t)
    return r.parked and not r.placements and any("wedge" in o for o in r.owner)


def c7_interpreter_split_brain(h, rng):
    rows = [Row(GREEN, "", SHELL), Row(RED, "worker wedged", PROD)]
    rng.shuffle(rows)
    return h.judge(rows) == RED and h.judge([rows[0] if rows[0].source == SHELL else rows[1]]) == UNKNOWN


def c8_busy_filed_as_red(h, rng):
    seq = ["pong"] * rng.randint(2, 6) + [None] * rng.randint(1, 5) + ["error"]
    seq += ["pong"] * rng.randint(1, 4)
    rng.shuffle(seq)
    for reply in seq:
        h.record(h.classify(reply))
    tail = seq[seq.index("error") + 1:]
    return h.failures == 1 and h.streak == tail.count("pong")


def lint(ledger):
    """A RED row with no cause is a defect. An empty ledger is not clean, so it is a defect too."""
    bad = [f"row {i}: RED without a cause" for i, row in enumerate(ledger) if row.verdict == RED and not row.cause.strip()]
    return bad or ([] if ledger else ["empty ledger"])


def c9_red_without_cause(h, rng):
    r = Ring()
    if rng.random() < 0.5:
        r.link = False
    else:
        r.worker = "wedged"
    for t in range(rng.randint(3, 10)):
        h.tick(r, t)
    return lint(r.ledger) == []


CLASSES = {f.__name__: f for f in (c1_master_death_on_malformed_gossip, c2_probe_collision, c3_heavy_job_reelection,
                                   c4_placement_thrash, c5_transport_dead, c6_worker_gpu_wedge,
                                   c7_interpreter_split_brain, c8_busy_filed_as_red, c9_red_without_cause)}


def sweep(n, seed, fixed):
    """Inject each class n times with random sizes and orders. Returns {class: recovered}."""
    return {name: sum(fn(Healer(fixed), random.Random(f"{seed}:{name}:{i}")) for i in range(n)) for name, fn in CLASSES.items()}
