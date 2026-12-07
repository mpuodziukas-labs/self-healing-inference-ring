"""Rebuild the generated README blocks from code. Deterministic: every random draw is seeded in evaluate.py."""
import pathlib, re, sys
HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE))
import evaluate, mutants

README = HERE / "README.md"


def blocks():
    rows = ["| mutant | tests that must go RED |", "|---|---|"]
    rows += [f"| {n} | `{t}` |" for n, _f, _o, _new, t in mutants.MUTANTS]
    rows += ["", f"{len(mutants.MUTANTS)} mutants. `make mutants` exits 0 only when every one is caught."]
    return {"results": evaluate.results(), "mutants": "\n".join(rows)}


def render(text, blks):
    for name, body in blks.items():
        pat = re.compile(rf"(<!-- regen:{name} -->\n).*?(\n<!-- /regen:{name} -->)", re.S)
        if len(pat.findall(text)) != 1:
            raise SystemExit(f"regen: README needs exactly one regen:{name} block")
        text = pat.sub(lambda m: m.group(1) + body + m.group(2), text)
    return text


def main():
    README.write_text(render(README.read_text(), blocks()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
