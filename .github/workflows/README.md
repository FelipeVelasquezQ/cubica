# workflows

`ci.yml` runs on every push and pull request, on Windows and Linux with Python 3.12 and 3.13:
lint and format checks (ruff), library validation (`cubica validate`), the test suite (with a
virtual display on Linux for the GUI tests) and a smoke run of `cubica quantities` on the example
project.
