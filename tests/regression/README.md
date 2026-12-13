# regression

`test_golden.py` compares the output of the engine, the quick take-off, the diagnosis and the
inventory with the JSON files in `golden/` (the `*_samples.json` files depend on the local
sample plans and are not versioned). Regenerate them with `pytest --update-golden` only
for intended changes, and explain the numeric difference in the commit message.
