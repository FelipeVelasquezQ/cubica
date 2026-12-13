# architecture

`test_layers.py` parses the source code and checks the rules of `CLAUDE.md`: allowed imports per
layer, no `print`/`exit` outside the interfaces, no `eval`, no silent `except` blocks, and a
README in every folder. Rules scheduled for a later refactoring are marked `xfail(strict=True)`.
