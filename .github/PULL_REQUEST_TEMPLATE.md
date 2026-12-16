<!-- Title: short summary, e.g. "fix: handle 16-bit grayscale TIFFs in Load Photo From Folder".
     The GitHub release lists merged PR titles under its notes.
     A PR that bumps the version also adds that version's section to CHANGELOG.md, which becomes the release notes.
     See "Releases" in CONTRIBUTING.md. -->

## What and why



## Checklist

- [ ] `ruff check --select F,E9 __init__.py photo_finish` and `python -m compileall -q __init__.py photo_finish` pass
- [ ] `pytest --hypothesis-profile=ci` passes
- [ ] `python .github/scripts/check_examples.py` passes (if examples changed)
- [ ] `pyproject.toml` `version` is unchanged (unless this PR is cutting a release)
