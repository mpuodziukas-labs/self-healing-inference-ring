import pathlib, subprocess, sys
from healring.election import scan, main

FIX = pathlib.Path(__file__).parent / "fixtures"
ROOT = pathlib.Path(__file__).parent.parent


def lines(name):
    return (FIX / name).read_text().splitlines()


def test_restart_then_election_is_green():
    assert scan(lines("restart_then_election.log"))[0] == "GREEN"


def test_lone_election_is_red_and_names_the_line():
    verdict, bad = scan(lines("lone_election.log"))
    assert verdict == "RED" and bad == ["00:15:41"]


def test_empty_log_is_red_not_green():
    assert scan([])[0] == "RED"
    assert scan(lines("empty.log"))[0] == "RED"


def test_log_with_no_parsable_lines_is_red():
    assert scan(["garbage", "more garbage"])[0] == "RED"


def test_window_boundary_120_is_green_121_is_red():
    r = "2026-10-04 00:00:00 node starting"
    assert scan([r, "2026-10-04 00:02:00 node elected master"])[0] == "GREEN"
    assert scan([r, "2026-10-04 00:02:01 node elected master"])[0] == "RED"


def test_restart_after_the_election_does_not_excuse_it():
    assert scan(["2026-10-04 00:00:00 node elected master", "2026-10-04 00:00:05 node starting"])[0] == "RED"


def test_only_the_unexplained_election_is_named():
    verdict, bad = scan(lines("restart_then_election.log") + ["2026-10-04 03:30:00 node elected master"])
    assert verdict == "RED" and bad == ["03:30:00"]


def test_cli_exit_codes():
    def rc(name):
        return subprocess.run([sys.executable, "-m", "healring.election", str(FIX / name)],
                              cwd=ROOT, capture_output=True).returncode
    assert rc("restart_then_election.log") == 0
    assert rc("lone_election.log") == 1
    assert rc("empty.log") == 1
    assert rc("does_not_exist.log") == 1
