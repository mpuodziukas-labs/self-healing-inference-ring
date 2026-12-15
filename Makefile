PY ?= python3

.PHONY: proof test mutants regen scrub

proof:
	./run.sh

# Offline: fake clocks and fixtures, no cluster, no model, no network.
test: scrub
	pytest -q

mutants:
	$(PY) mutants.py

# Rebuild the generated README blocks from code (seeded, deterministic).
regen:
	$(PY) regen.py

# Tracked code and docs must hold no dotted-quad address.
scrub:
	$(PY) scrub.py

.PHONY: selftest
selftest: mutants  ## planted-bug run: every planted bug must be caught
