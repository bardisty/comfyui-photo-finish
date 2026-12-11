# Contributing

Thanks for looking. Photo Finish is a focused ComfyUI node pack, so the workflow below is short.

## Layout

- `__init__.py` — ComfyUI entrypoint (`comfy_entrypoint` and `WEB_DIRECTORY`).
- `photo_finish/` — node definitions (`finish.py`, `restore.py`, `pipeline.py`) and pure-Python/PyTorch processing modules (`color.py`, `effects.py`, `perspective.py`, `transfer.py`, `scene.py`, `caption.py`, `delivery.py`, `faceid.py`, `claude_llm.py`, `streamvideo.py`).
- `js/` — ComfyUI frontend extensions served directly as ES modules (`corner_pin.js`, `qa_gate.js`, `run_info.js`).
- `examples/` — example workflows (`.json`), template thumbnails (`.jpg`), and sample photos in `examples/media/`.
- `tests/` — pytest + Hypothesis suite covering the standalone modules without needing a ComfyUI install, plus a Node/Bun parity test for `js/corner_pin.js`.
- `.github/comfyui-compat/` — end-to-end compatibility harness that runs the pack against released ComfyUI and frontend builds.

## Setup

Tests run without ComfyUI in any Python 3.10+ environment with PyTorch, NumPy, and Pillow:

```sh
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install numpy pillow ruff "pytest>=8" "hypothesis>=6.100"
```

Node.js (22+) or Bun is optional locally; when present, `tests/test_corner_pin_parity.py` checks that `js/corner_pin.js` matches `photo_finish/perspective.py`.

## Checks

Run these before opening a pull request (they match the required CI checks):

```sh
python -m compileall -q __init__.py photo_finish
ruff check --select F,E9 __init__.py photo_finish
python .github/scripts/check_examples.py
pytest --hypothesis-profile=ci
```

For heavier fuzzing on math or geometry changes:

```sh
pytest --hypothesis-profile=thorough
```

If you edit files in `js/`, check ES module syntax with Node:

```sh
for f in js/*.js; do cp "$f" "/tmp/$(basename "$f" .js).mjs" && node --check "/tmp/$(basename "$f" .js).mjs"; done
```

## Example workflows and media

- Every workflow in `examples/*.json` needs a matching `.jpg` thumbnail next to it, and every Photo Finish or MiniMax H3 Pro node must carry its `properties.cnr_id` so ComfyUI's missing-node dialog offers the right pack. `check_examples.py` enforces both.
- Sample images go in `examples/media/` and are excluded from the Comfy Registry package by `.comfyignore`. Keep new sample photos public-domain or permissively licensed and credit them in `README.md`.

## Pull requests and releases

- Keep PR titles clear and concise—GitHub uses them to generate release notes.
- Don't bump `version` in `pyproject.toml` in feature or bug-fix PRs. Releases are cut in their own PR; merging a version bump on `main` automatically creates the `vX.Y.Z` tag, GitHub release, and Comfy Registry upload.
