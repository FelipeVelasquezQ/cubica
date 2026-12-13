# golden

Expected results frozen by the regression tests. Regenerate with
`.venv\Scripts\python -m pytest tests/regression --update-golden` only after an intended change,
and explain the numeric difference in the commit message. `*_samples.json` files depend on local
sample plans and are not committed.
