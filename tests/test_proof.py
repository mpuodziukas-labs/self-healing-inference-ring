import pathlib
import evaluate, mutants, regen

README = (pathlib.Path(__file__).parent.parent / "README.md").read_text()


def test_readme_results_table_matches_evaluate_output():
    assert evaluate.results() in README, "README results table drifted from evaluate.py"


def test_readme_mutant_table_matches_mutants_py():
    assert regen.blocks()["mutants"] in README, "README mutant table drifted from mutants.py"
    for name, *_ in mutants.MUTANTS:
        assert f"| {name} |" in README, f"README misses mutant: {name}"


def test_regen_is_a_fixed_point_on_the_committed_readme():
    assert regen.render(README, regen.blocks()) == README


def test_every_mutant_pattern_exists_exactly_once():
    root = pathlib.Path(mutants.ROOT)
    for name, f, old, new, test in mutants.MUTANTS:
        assert (root / f).read_text().count(old) == 1, name
        assert (root / test).exists(), name
