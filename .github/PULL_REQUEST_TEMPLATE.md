<!-- Title: short summary, e.g. "fix: handle 16-bit grayscale TIFFs in Load Photo From Folder".
     GitHub uses merged PR titles to generate the release notes. -->

## What and why



## Checklist

- [ ] `ruff check --select F,E9 __init__.py photo_finish` and `python -m compileall -q __init__.py photo_finish` pass
- [ ] `pytest --hypothesis-profile=ci` passes
- [ ] `python .github/scripts/check_examples.py` passes (if examples changed)
- [ ] `pyproject.toml` `version` is unchanged (unless this PR is cutting a release)
