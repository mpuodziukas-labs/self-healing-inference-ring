# self-healing-inference-ring

Proves: self-healing reliability engineering for a local inference cluster. Verify in 60 s with `./run.sh` (or `make proof`).

Where this fits: NIST SP 800-53 Rev. 5 families Contingency Planning; System and Information Integrity (family names only, no control text claimed). Sources in SOURCES.md.

A two-node local inference cluster went down every hour and flapped under load with nobody awake to fix it.

## Business problem

Two machines served one local model. Every hour the master process exited, and under load the cluster dropped a node and re-elected. Nobody was awake, so each outage lasted until a person noticed. Four failure classes caused it. This repo reproduces each one in a few dozen lines of standard-library Python, with no cluster, no model and no network, then shows the fix and a test that goes RED if the fix is removed.

## Run it in 60 seconds

```
python3 -m pip install pytest
./run.sh
```

`run.sh` runs three steps and exits 0 only if all pass: `evaluate.py` (each class without and with its fix), `pytest` (64 tests), and `mutants.py` (25 mutants, each removes one fix in a scratch copy). On a laptop it takes about 15 seconds.

## The four classes

| Class | Symptom | Fix in this repo | Code |
|---|---|---|---|
| Poison message | An async receive loop died on one message that failed validation. The sender re-sent it every hour, so the process exited every hour. | Drop the message, log it with its sender, keep receiving. A bug in the handler is not swallowed. | `healring/poison.py` |
| Probe collision | Two health probers shared a server that answers one request at a time. One got an empty reply and reported RED on a healthy cluster. | An `mkdir` mutex plus a shared receipt. A receipt is trusted only when it is fresh, ok and matched to the same ident. A negative receipt is never trusted. Busy is reported as BUSY, never RED. | `healring/probe.py` |
| Heavy jobs overlap | Builds and lint runs on the master starved its heartbeat, so the other node started an election. | One machine-wide lock with stale takeover (dead pid), a wait for low load, and exit 75 when the wait runs out. | `healring/heavylock.py` |
| Unprompted election | An election with no restart before it is the signal that something else went wrong, but a plain election alert also fires after every normal restart. | A log detector that is RED on an election with no restart marker in the 120 s before it, and RED on an empty log. | `healring/election.py` |

## Nine more classes in the ring simulation

`healring/ring.py` is a small deterministic ring (master, worker, link, placement, a ledger of verdict rows) and a `Healer`. Each class is a scenario with a binary oracle. `Healer(fixed=False)` is the healer as it behaved before the fix; the tests require its oracle to fail and the fixed healer's to pass, and `evaluate.py` injects each class 200 times at random.

| Class | Correct response (the oracle) |
|---|---|
| c1 master death on malformed gossip | The master restarts within 30 s, every good message is still processed, zero reboots. |
| c2 probe collision | Two probes at once: one GREEN, the other BUSY. Never RED. |
| c3 heavy job re-election | One heavy job at a time, the others get BUSY, zero elections. |
| c4 placement thrash | Placement attempts back off (gaps grow), stop after three, one owner action. |
| c5 transport dead | No single-node fallback. RED with cause "link down" and one owner action. |
| c6 worker GPU wedge | The worker is parked, zero placements, one owner action. |
| c7 interpreter split-brain | Only a verdict from the production interpreter counts. An operator-shell verdict alone is UNKNOWN. |
| c8 busy filed as red | A timeout is UNKNOWN. UNKNOWN adds nothing to the failure budget or the success streak. |
| c9 red without cause | Every RED row carries a cause. `lint` flags a cause-less RED and an empty ledger. |

## Results

Output of `python3 evaluate.py`. The "without the fix" column runs the buggy version kept in each module (`recv_loop_naive`, `probe_naive`, no lock, `scan_naive`). A test (`tests/test_proof.py`) fails if this table drifts from the code.

| failure class | without the fix | with the fix |
|---|---|---|
| poison message | 1/2 good delivered, loop died | 2/2 good delivered, alive, 1 dropped and logged |
| probe collision | GREEN+RED, 2 requests | GREEN+GREEN, 1 request |
| two heavy jobs | 2 run at once | 1 runs, the other exits 75; free lock runs rc 0 |
| unprompted election | 1/3 fixtures right | 3/3 fixtures right |

Random injection, 200 runs per class (random sizes and orders, seed 20261006), correct responses out of 200.

| class | without the fix | with the fix |
|---|---|---|
| c1_master_death_on_malformed_gossip | 0/200 | 200/200 |
| c2_probe_collision | 0/200 | 200/200 |
| c3_heavy_job_reelection | 0/200 | 200/200 |
| c4_placement_thrash | 0/200 | 200/200 |
| c5_transport_dead | 0/200 | 200/200 |
| c6_worker_gpu_wedge | 0/200 | 200/200 |
| c7_interpreter_split_brain | 0/200 | 200/200 |
| c8_busy_filed_as_red | 0/200 | 200/200 |
| c9_red_without_cause | 0/200 | 200/200 |

## Exact output of `./run.sh`

The pytest line also prints a run time, which differs per machine and is left out here.

```
| failure class | without the fix | with the fix |
|---|---|---|
| poison message | 1/2 good delivered, loop died | 2/2 good delivered, alive, 1 dropped and logged |
| probe collision | GREEN+RED, 2 requests | GREEN+GREEN, 1 request |
| two heavy jobs | 2 run at once | 1 runs, the other exits 75; free lock runs rc 0 |
| unprompted election | 1/3 fixtures right | 3/3 fixtures right |

Random injection, 200 runs per class (random sizes and orders, seed 20261006), correct responses out of 200.

| class | without the fix | with the fix |
|---|---|---|
| c1_master_death_on_malformed_gossip | 0/200 | 200/200 |
| c2_probe_collision | 0/200 | 200/200 |
| c3_heavy_job_reelection | 0/200 | 200/200 |
| c4_placement_thrash | 0/200 | 200/200 |
| c5_transport_dead | 0/200 | 200/200 |
| c6_worker_gpu_wedge | 0/200 | 200/200 |
| c7_interpreter_split_brain | 0/200 | 200/200 |
| c8_busy_filed_as_red | 0/200 | 200/200 |
| c9_red_without_cause | 0/200 | 200/200 |

2 failed, 62 passed

control 5/5 test files pass unmodified
RED  poison: let the error escape
RED  poison: drop without the sender
RED  probe: no mutex
RED  probe: trust a negative receipt
RED  probe: ignore ident
RED  probe: ignore receipt age
RED  probe: never take over a stale lock
RED  heavy: wait forever, never exit 75
RED  heavy: never take over a dead pid
RED  heavy: steal an unreadable pid
RED  heavy: ignore load
RED  election: empty log is green
RED  election: no window
RED  election: any restart ever excuses
RED  ring c1: supervisor never restarts the master
RED  ring c2: second probe not held back
RED  ring c3: no heavy-run lock
RED  ring c4: placement never gives up
RED  ring c4: no backoff
RED  ring c5: single-node fallback kept
RED  ring c6: wedged worker not parked
RED  ring c7: operator-shell verdict trusted
RED  ring c8: timeout filed as RED
RED  ring c9: RED filed without its cause
RED  ring c9: lint calls an empty ledger clean
mutants killed 25/25
```

## Mutants

Each mutant removes one fix from a scratch copy of the code. The tests for that class must go RED (a hang counts as RED). A control copy of each test file must pass first, so a RED means the fix mattered. `mutants.py` fails if any mutant stays alive or any pattern stops matching exactly once.

## Honesty Statement

This code is a clean-room reproduction written for this repo. The production fixes ran on a private two-node cluster and are not published here. The failure shapes come from one night of real incidents: the hourly master exit, a probe collision that wrote a false RED, and one master re-election that dropped a runner. The cluster re-placed its runner and served again after about four minutes. That self-heal happened once, and it was done by the cluster's own restart logic, not by the code in this repo. Nothing here has been run against a real cluster, and the numbers above come from the synthetic fixtures and fake clocks in this repo.

## Limitations

1. The poison-message code validates a three-field JSON shape. The real message schema was larger.
2. The probe mutex trusts file timestamps and process ids on one machine. It does not work across machines or on a network file system.
3. The heavy-job lock assumes one host. An unreadable pid file is treated as held, so a lock directory created by a crash between `mkdir` and the pid write blocks callers until their wait ends and they exit 75.
4. The election detector reads two fixed marker phrases and a fixed 120 s window. It says an election was unexplained. It does not say why it happened.
5. The link between load and elections is a hypothesis. The load-wait in the heavy-job lock is a mitigation, and this repo does not prove that load causes elections.
6. The fixtures are three small log files. The tests prove the logic and the boundary cases, not detection quality on real logs.
7. Thread timing in the collision tests is controlled with an event, so the tests are deterministic, but a real server collides at arbitrary moments.
8. The ring simulation (`healring/ring.py`) is a model with no GPU, no link and no processes. Its nine oracles say what the correct response is, not that a real ring gives it. The random injection varies sizes and orders, not real timings, so its N/N figures show the oracle is met on every run, not a failure rate.

## Files

```
healring/poison.py      receive loop, buggy and fixed
healring/probe.py       mkdir mutex, receipt, one-request server, buggy and fixed prober
healring/heavylock.py   machine-wide lock with stale takeover, load wait, exit 75
healring/election.py    unprompted-election detector, buggy and fixed
healring/ring.py        deterministic two-node ring, the healer, nine failure-class scenarios, the sweep
evaluate.py             the before and after table
mutants.py              the mutation check
tests/                  64 tests and three log fixtures
run.sh, Makefile        the one command
```

## License

MIT, see [LICENSE](LICENSE).
