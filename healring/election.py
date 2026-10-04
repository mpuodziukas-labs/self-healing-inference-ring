"""Class 4: RED when a master election has no restart marker in the 120 s before it."""
import datetime, sys

RESTART, ELECTION = "node starting", "node elected master"


def _parse(line):
    try:
        return datetime.datetime.strptime(line[:19], "%Y-%m-%d %H:%M:%S"), line[20:]
    except ValueError:
        return None


def scan_naive(lines):
    """The bug: alert on every election (noisy after a restart) and call an empty log clean."""
    return ("RED" if any(ELECTION in t for _, t in filter(None, map(_parse, lines))) else "GREEN"), []


def scan(lines, window=120):
    events = [e for e in map(_parse, lines) if e]
    if not events:
        return "RED", []                                # no evidence is never GREEN
    restarts, bad = [], []
    for ts, text in events:
        if RESTART in text:
            restarts.append(ts)
        elif ELECTION in text:
            if not any(0 <= (ts - r).total_seconds() <= window for r in restarts):
                bad.append(ts.strftime("%H:%M:%S"))
    return ("RED" if bad else "GREEN"), bad


def main(argv):
    try:
        lines = open(argv[0]).read().splitlines()
    except (IndexError, OSError):
        lines = []
    verdict, bad = scan(lines)
    print(verdict, "unexplained election at " + ", ".join(bad) if bad else ("no evidence" if not lines else ""))
    return 0 if verdict == "GREEN" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
