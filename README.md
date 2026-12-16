# self-healing-inference-ring

Shows: self-healing reliability engineering for a local inference cluster. Verify with `make test`, or run the whole proof with `make proof`.

<!-- if-then:begin sha=79ba6073 -->
Shows each healing fix is load-bearing: its failure class fails without the fix.

| if | then | expect |
|---|---|---|
| you want to see the failure-class table with and without each fix; no exit 1 demo exists, so this is the evaluator with exit 0 | run `python3 evaluate.py` | exit 0, last lines below |

```text
| c5_transport_dead | 0/200 | 200/200 |
| c6_worker_gpu_wedge | 0/200 | 200/200 |
| c7_interpreter_split_brain | 0/200 | 200/200 |
| c8_busy_filed_as_red | 0/200 | 200/200 |
| c9_red_without_cause | 0/200 | 200/200 |
```

| caught | limit |
|---|---|
| four failure classes fail without the fix and pass with it; nine ring classes fail without the fix and pass with it over seeded injections | The poison-message code validates a three-field JSON shape; the probe mutex trusts file timestamps and pids on one machine. |

Exit 0 means these checks passed on this repo's own cases. It does not grade any other result.
<!-- if-then:end -->

Where this fits: NIST SP 800-53 Rev. 5 families Contingency Planning; System and Information Integrity (family names only, no control text claimed). Sources in SOURCES.md.

A two-node local inference cluster went down every hour and flapped under load with nobody awake to fix it.

## Business problem

Two machines served one local model. Every hour the master process exited, and under load the cluster dropped a node and re-elected. Nobody was awake, so each outage lasted until a person noticed. Four failure classes caused it. This repo reproduces each one in a few dozen lines of standard-library Python, with no cluster, no model and no network. It then shows the fix and a test that goes RED if the fix is removed.

The buyer question this answers: when the on-call human is asleep, what stops a bad message from taking the service down? What stops a duplicate health probe or a batch job? How do you know the stop still works after the next refactor?

## Quickstart

```sh
make test
```

`make selftest` runs the planted-bug check: each planted bug must make the tests fail.

## Repro

```
python3 -m pip install --require-hashes -r requirements-dev.txt
make test      # unit tests, offline
make mutants   # remove each fix in a scratch copy, the tests must go RED
make regen     # rebuild the tables below from code
make proof     # evaluate, tests and mutants in one run
```

`make test` needs no cluster, no model and no network. The clock is faked and the fixtures are three small log files in `tests/fixtures`.

## Design decisions and trade-offs

- **Buggy and fixed code live in the same module** (`recv_loop_naive` next to `recv_loop`, `probe_naive` next to `probe`). The before and after columns run the same file with one fix switched, so the difference is the fix and nothing else. The cost is that the repo ships known-bad code on purpose.
- **Mutation check instead of a coverage number.** Coverage says a line ran. A mutant says the tests notice when the fix is gone. Each mutant removes one fix in a scratch copy, and a control copy must pass first so a RED means the fix mattered.
- **BUSY is not RED.** A timeout or a held lock is UNKNOWN or BUSY. Filing it as RED paged a human for a healthy cluster. The trade-off is that a real fault can hide behind BUSY for one probe interval.
- **An empty log is RED.** No evidence is treated as failure, so a dead log shipper cannot read as healthy. The trade-off is a false alarm when logging is down for an unrelated reason.
- **`mkdir` as the mutex.** It is atomic on one POSIX host and needs no daemon. It does not work across machines (see limits).
- **Standard library only and a deterministic ring model.** Tests never flake on timing. The model cannot show real timing behaviour (see limits).

## Latency, throughput and the reliability objective

This repo measures no request latency and no tokens per second. There is no model and no traffic, so any such figure would be invented. Time in the ring simulation is a fake clock with two constants in `healring/ring.py`. A simulated master restart takes `RESTART_S` = 5 s. The oracle for class c1 bounds recovery at `RESTART_BOUND_S` = 30 s.

The reliability objective the oracles encode: the master is back within 30 s of dying. Every good message is still processed. A human is asked at most once per fault. No availability percentage or error-budget burn rate is claimed, because that needs real traffic. What the oracles do enforce about the budget is that an UNKNOWN verdict (class c8) adds nothing to the failure budget or the success streak.

## The four classes

| Class | Symptom | Fix in this repo | Code |
|---|---|---|---|
| Poison message | An async receive loop died on one message that failed validation. The sender re-sent it every hour, so the process exited every hour. | Drop the message, log it with its sender, keep receiving. A bug in the handler is not swallowed. | `healring/poison.py` |
| Probe collision | Two health probers shared a server that answers one request at a time. One got an empty reply and reported RED on a healthy cluster. | An `mkdir` mutex plus a shared receipt. A receipt is trusted only when it is fresh, ok and matched to the same ident. A negative receipt is never trusted. Busy is reported as BUSY, never RED. | `healring/probe.py` |
| Heavy jobs overlap | Builds and lint runs on the master starved its heartbeat, so the other node started an election. | One machine-wide lock with stale takeover (dead pid), a wait for low load, and exit 75 when the wait runs out. | `healring/heavylock.py` |
| Unprompted election | An election with no restart before it is the signal that something else went wrong, but a plain election alert also fires after every normal restart. | A log detector that is RED on an election with no restart marker in the 120 s before it, and RED on an empty log. | `healring/election.py` |

## Nine more classes in the ring simulation

`healring/ring.py` is a small deterministic ring (master, worker, link, placement, a ledger of verdict rows) and a `Healer`. Each class is a scenario with a binary oracle. `Healer(fixed=False)` is the healer as it behaved before the fix. The tests require its oracle to fail and the fixed healer's to pass. `evaluate.py` injects each class 200 times at random.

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

Generated by `make regen` from `evaluate.py`. The "without the fix" column runs the buggy version kept in each module. A test (`tests/test_proof.py`) fails if this block drifts from the code, and `make regen` leaves a clean checkout unchanged. The random injection uses seed 20261006, so a rerun prints the same numbers.

<!-- regen:results -->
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
<!-- /regen:results -->

## Mutants

Each mutant removes one fix from a scratch copy of the code. The tests for that class must go RED (a hang counts as RED). A control copy of each test file must pass first, so a RED means the fix mattered. `make mutants` fails if any mutant stays alive or any pattern stops matching exactly once. The list below is generated from `mutants.py`; whether each one is caught is what `make mutants` shows.

<!-- regen:mutants -->
| mutant | tests that must go RED |
|---|---|
| poison: let the error escape | `tests/test_poison.py` |
| poison: drop without the sender | `tests/test_poison.py` |
| probe: no mutex | `tests/test_probe.py` |
| probe: trust a negative receipt | `tests/test_probe.py` |
| probe: ignore ident | `tests/test_probe.py` |
| probe: ignore receipt age | `tests/test_probe.py` |
| probe: never take over a stale lock | `tests/test_probe.py` |
| heavy: wait forever, never exit 75 | `tests/test_heavylock.py` |
| heavy: never take over a dead pid | `tests/test_heavylock.py` |
| heavy: steal an unreadable pid | `tests/test_heavylock.py` |
| heavy: ignore load | `tests/test_heavylock.py` |
| election: empty log is green | `tests/test_election.py` |
| election: no window | `tests/test_election.py` |
| election: any restart ever excuses | `tests/test_election.py` |
| ring c1: supervisor never restarts the master | `tests/test_ring.py` |
| ring c2: second probe not held back | `tests/test_ring.py` |
| ring c3: no heavy-run lock | `tests/test_ring.py` |
| ring c4: placement never gives up | `tests/test_ring.py` |
| ring c4: no backoff | `tests/test_ring.py` |
| ring c5: single-node fallback kept | `tests/test_ring.py` |
| ring c6: wedged worker not parked | `tests/test_ring.py` |
| ring c7: operator-shell verdict trusted | `tests/test_ring.py` |
| ring c8: timeout filed as RED | `tests/test_ring.py` |
| ring c9: RED filed without its cause | `tests/test_ring.py` |
| ring c9: lint calls an empty ledger clean | `tests/test_ring.py` |

25 mutants. `make mutants` exits 0 only when every one is caught.
<!-- /regen:mutants -->

## Honesty Statement

This code is a clean-room reproduction written for this repo. The production fixes ran on a private two-node cluster and are not published here. The failure shapes come from one night of real incidents. They are the hourly master exit, a probe collision that wrote a false RED, and one master re-election that dropped a runner. The cluster re-placed its runner and served again after about four minutes. That self-heal happened once, and it was done by the cluster's own restart logic, not by the code in this repo. Nothing here has been run against a real cluster, and the numbers above come from the synthetic fixtures and fake clocks in this repo.

## Limitations

1. The poison-message code validates a three-field JSON shape. The real message schema was larger.
2. The probe mutex trusts file timestamps and process ids on one machine. It does not work across machines or on a network file system.
3. The heavy-job lock assumes one host. An unreadable pid file is treated as held. So a lock directory created by a crash between `mkdir` and the pid write blocks callers until their wait ends and they exit 75.
4. The election detector reads two fixed marker phrases and a fixed 120 s window. It says an election was unexplained. It does not say why it happened.
5. The link between load and elections is a hypothesis. The load-wait in the heavy-job lock is a mitigation, and this repo does not prove that load causes elections.
6. The fixtures are three small log files. The tests prove the logic and the boundary cases, not detection quality on real logs.
7. Thread timing in the collision tests is controlled with an event, so the tests are deterministic, but a real server collides at arbitrary moments.
8. The ring simulation (`healring/ring.py`) is a model with no GPU, no link and no processes. Its nine oracles say what the correct response is, not that a real ring gives it. The random injection varies sizes and orders, not real timings. So its N/N figures show the oracle is met on every run, not a failure rate.
9. No latency, throughput or availability figure is measured (see above).

## Files

```
healring/poison.py      receive loop, buggy and fixed
healring/probe.py       mkdir mutex, receipt, one-request server, buggy and fixed prober
healring/heavylock.py   machine-wide lock with stale takeover, load wait, exit 75
healring/election.py    unprompted-election detector, buggy and fixed
healring/ring.py        deterministic two-node ring, the healer, nine failure-class scenarios, the sweep
evaluate.py             the before and after table
mutants.py              the mutation check
regen.py                rewrites the generated README blocks from code
SPEC.md                 one row per claim, each with its proving command
tests/                  unit tests and three log fixtures
Makefile, run.sh        test, mutants, regen, proof
```

## License

MIT, see [LICENSE](LICENSE).
