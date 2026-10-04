"""Mutation check: remove each fix in a scratch copy, the matching tests must go RED. A control copy must pass first."""
import pathlib, shutil, subprocess, sys, tempfile
ROOT = pathlib.Path(__file__).parent
# (name, file, text to remove, text to put in, test file that must fail)
MUTANTS = [
    ("poison: let the error escape", "healring/poison.py", "        except ValidationError as e:", "        except KeyError as e:", "tests/test_poison.py"),
    ("poison: drop without the sender", "healring/poison.py", "sender={e.sender}", "sender=unknown", "tests/test_poison.py"),
    ("probe: no mutex", "healring/probe.py", "                os.mkdir(self.path)\n                for name", "                for name", "tests/test_probe.py"),
    ("probe: trust a negative receipt", "healring/probe.py", 'rec.get("ok") is not True or ', "", "tests/test_probe.py"),
    ("probe: ignore ident", "healring/probe.py", ' or rec.get("ident") != ident', "", "tests/test_probe.py"),
    ("probe: ignore receipt age", "healring/probe.py", "return 0 <= age <= max_age", "return True", "tests/test_probe.py"),
    ("probe: never take over a stale lock", "healring/probe.py", "if self._age() > self.stale:", "if False:", "tests/test_probe.py"),
    ("heavy: wait forever, never exit 75", "healring/heavylock.py", "if clock() >= deadline:\n                return EX_TEMPFAIL\n            sleep(poll)\n    try:", "sleep(poll)\n    try:", "tests/test_heavylock.py"),
    ("heavy: never take over a dead pid", "healring/heavylock.py", "return not pid_alive(pid)", "return False", "tests/test_heavylock.py"),
    ("heavy: steal an unreadable pid", "healring/heavylock.py", "        return False                                    # unreadable", "        return True                                    # unreadable", "tests/test_heavylock.py"),
    ("heavy: ignore load", "healring/heavylock.py", "while max_load is not None and load_fn() >= max_load:", "while False:", "tests/test_heavylock.py"),
    ("election: empty log is green", "healring/election.py", 'return "RED", []                                # no evidence', 'return "GREEN", []                                # no evidence', "tests/test_election.py"),
    ("election: no window", "healring/election.py", "0 <= (ts - r).total_seconds() <= window", "0 <= (ts - r).total_seconds()", "tests/test_election.py"),
    ("election: any restart ever excuses", "healring/election.py", "0 <= (ts - r).total_seconds() <= window", "True", "tests/test_election.py"),
]


def pytest_rc(tree, test):
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", test],
                           cwd=tree, capture_output=True, timeout=8,
                           env={"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"})
    except subprocess.TimeoutExpired:
        return 124                                      # a mutant that hangs the tests is caught
    return r.returncode


def fresh(tmp, name):
    dst = pathlib.Path(tmp) / name
    shutil.copytree(ROOT, dst, ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache"))
    return dst


def main():
    killed = 0
    with tempfile.TemporaryDirectory() as tmp:
        for t in sorted({m[4] for m in MUTANTS}):
            if pytest_rc(fresh(tmp, "control-" + pathlib.Path(t).stem), t) != 0:
                print(f"control FAIL {t}"); return 1
        print(f"control {len({m[4] for m in MUTANTS})}/{len({m[4] for m in MUTANTS})} test files pass unmodified")
        for i, (name, f, old, new, test) in enumerate(MUTANTS):
            tree = fresh(tmp, f"m{i}")
            src = (tree / f).read_text()
            if src.count(old) != 1:
                print(f"mutant {name}: pattern matched {src.count(old)} times, want 1"); return 1
            (tree / f).write_text(src.replace(old, new))
            red = pytest_rc(tree, test) != 0
            killed += red
            print(f"{'RED ' if red else 'LIVE'} {name}")
    print(f"mutants killed {killed}/{len(MUTANTS)}")
    return 0 if killed == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main())
