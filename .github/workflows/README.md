# workflows

`ci.yml` runs on every push and pull request, on Windows and Linux with Python 3.12 and 3.13:
lint and format checks (ruff), library validation (`cubica validate`), the test suite (with a
virtual display on Linux for the GUI tests) and a smoke run of `cubica quantities` on the example
project.

`release.yml` runs when a version tag is created (by pushing it, or by publishing a release on
GitHub), or by hand with an existing tag: it runs the tests on Windows, builds `Cubica.exe` with
`packaging\build.bat` and attaches `Cubica-<version>-windows.zip` (the executable, the editable
data, the templates and the license) to the release. A release written on GitHub keeps its text;
one that does not exist yet is created with generated notes.
