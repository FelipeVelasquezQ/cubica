# workflows

`ci.yml` runs on every push and pull request, on Windows and Linux with Python 3.12 and 3.13:
lint and format checks (ruff), library validation (`cubica validate`), the test suite (with a
virtual display on Linux for the GUI tests) and a smoke run of `cubica quantities` on the example
project.

`release.yml` runs when a version tag is pushed (`git push origin v0.3.0`), or by hand with an
existing tag: it runs the tests on Windows, builds `Cubica.exe` with `packaging\build.bat` and
publishes the GitHub release, with that version's notes from `CHANGELOG.md` and
`Cubica-<version>-windows.zip` attached (the executable, the editable data, the templates and the
license).
