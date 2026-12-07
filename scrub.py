"""Fail if a tracked code or doc file holds a dotted-quad address."""
import pathlib, re, subprocess, sys

HERE = pathlib.Path(__file__).parent
QUAD = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
EXT = {".py", ".md", ".yml", ".sh", ".txt", ".ini", ".toml", ".json"}


def hits(root):
    names = subprocess.run(["git", "ls-files"], cwd=root, capture_output=True, text=True, check=True).stdout.split("\n")
    found = []
    for n in filter(None, names):
        p = pathlib.Path(root) / n
        if p.suffix in EXT or p.name == "Makefile":
            for i, line in enumerate(p.read_text(errors="replace").splitlines(), 1):
                if QUAD.search(line):
                    found.append(f"{n}:{i}")
    return found


if __name__ == "__main__":
    bad = hits(HERE)
    if bad:
        print("scrub: IP literal at " + ", ".join(bad))
        sys.exit(1)
    print("scrub: no IP literals")
