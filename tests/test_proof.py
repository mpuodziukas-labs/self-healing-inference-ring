import pathlib
import evaluate, mutants

README = (pathlib.Path(__file__).parent.parent / "README.md").read_text()


def test_readme_results_table_matches_evaluate_output():
    assert evaluate.results() in README, "README results table drifted from evaluate.py"


def test_readme_lists_every_mutant_and_the_count():
    for name, *_ in mutants.MUTANTS:
        assert f"RED  {name}" in README, f"README misses mutant: {name}"
    assert f"mutants killed {len(mutants.MUTANTS)}/{len(mutants.MUTANTS)}" in README


def test_every_mutant_pattern_exists_exactly_once():
    root = pathlib.Path(mutants.ROOT)
    for name, f, old, new, test in mutants.MUTANTS:
        assert (root / f).read_text().count(old) == 1, name
        assert (root / test).exists(), name
