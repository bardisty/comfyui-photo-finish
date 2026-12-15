# Contributing

Bug reports and pull requests are welcome. Most of the image-processing code is separate from the ComfyUI node wrappers, so you can run the test suite without installing ComfyUI.

For security issues, use [GitHub's private advisory form](https://github.com/bardisty/comfyui-photo-finish/security/advisories/new) instead of opening a public issue. See [SECURITY.md](SECURITY.md) for details.

## Repository layout

| Path | What's in it |
| --- | --- |
| `__init__.py` | ComfyUI entry point (`comfy_entrypoint` and `WEB_DIRECTORY`). |
| `photo_finish/` | ComfyUI node definitions (`finish.py`, `restore.py`, `pipeline.py`) and the Python/PyTorch modules behind them. |
| `js/` | Frontend scripts that ComfyUI serves directly as ES modules (`corner_pin.js`, `qa_gate.js`, `run_info.js`). |
| `examples/` | Example workflows (`.json`), template thumbnails (`.jpg`), and sample photos in `examples/media/`. |
| `docs/` | Detailed examples guide (`docs/examples.md`), node reference (`docs/nodes.md`), and documentation media in `docs/images/` (images are excluded from the registry package by `.comfyignore`). |
| `tests/` | Pytest and Hypothesis tests for the standalone modules, plus a parity test that checks `js/corner_pin.js` against `photo_finish/perspective.py`. |
| `.github/comfyui-compat/` | Compatibility checks that run the pack against released ComfyUI and frontend builds. |

## Local setup

The test suite runs in any Python 3.10+ environment with PyTorch, NumPy, and Pillow. If you're setting up a fresh venv, install the CPU build of PyTorch. It's a fraction of the size of the default CUDA download and is all the tests need:

```sh
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install numpy pillow ruff "pytest>=8" "hypothesis>=6.100"
```

Node.js 22+ or Bun is optional locally. If either is on your `PATH`, `tests/test_corner_pin_parity.py` runs `js/corner_pin.js` and checks that its preview geometry matches `photo_finish/perspective.py`. Without one, pytest skips that file locally, though CI requires it.

To test changes inside ComfyUI itself, such as node wiring or `js/` edits, clone or symlink this repo into `ComfyUI/custom_nodes/` and restart ComfyUI.

## Checks

Run these before opening a pull request. CI runs the same commands:

```sh
python -m compileall -q __init__.py photo_finish
ruff check --select F,E9 __init__.py photo_finish
python .github/scripts/check_examples.py
pytest --hypothesis-profile=ci
```

The `ci` profile feeds Hypothesis a fixed set of inputs, so a failure comes from your change rather than a different random seed. If you change math or geometry code, run the `thorough` profile as well. It raises Hypothesis from 100 to 2,000 examples per test:

```sh
pytest --hypothesis-profile=thorough
```

If you edit anything in `js/`, check its syntax with Node. There's no `package.json` here to mark `.js` files as ES modules, so copy each file to a temporary `.mjs` path first:

```sh
for f in js/*.js; do
  tmp="/tmp/$(basename "$f" .js).mjs"
  cp "$f" "$tmp" && node --check "$tmp"
done
```

## Example workflows and media

`python .github/scripts/check_examples.py` checks every workflow in `examples/*.json` for four things:

- A matching `.jpg` template thumbnail next to the `.json` file.
- `properties.cnr_id` set on every Photo Finish (`photo-finish`) and MiniMax H3 Pro (`minimax-h3-pro`) node, so ComfyUI's missing-node dialog points to the right pack.
- Hugging Face download links in `properties.models` for any model files a node loads, so ComfyUI's missing-models dialog can download them.
- Favorited inputs (`extra.favoritedWidgets`) for the settings users are meant to change, on blue **Change:** nodes. Keep editable captions favorited on the red **Web Export** node.

Edit the checked-in workflow JSON directly. Preserve the graph, widget values and layout when changing presentation. Use a **Start here** group and a Markdown note with numbered steps, linked sample files and guidance for other photos. Include a legend table with an emoji and a written color name for each node color used in the workflow. Keep both copies of note text in sync.

Use green for temporary previews and comparisons, red for file writers, orange for samplers, black for model loaders and brown for notes. Leave other processing nodes at the default gray. The exact color pairs are in [.github/scripts/check_examples.py](.github/scripts/check_examples.py).

Sample photos go in `examples/media/`, which `.comfyignore` excludes from the Comfy Registry package so installs stay small. Only add public-domain or permissively licensed photos, and credit them under **Photo credits** in [README.md](README.md). When adding an example or node, update its entry in [README.md](README.md) along with [docs/examples.md](docs/examples.md) or [docs/nodes.md](docs/nodes.md).

## Pull requests and releases

Write the PR title as a short summary of the change, like `fix: handle 16-bit grayscale TIFFs in Load Photo From Folder`. GitHub pulls merged PR titles straight into the release notes.

Leave `version` in `pyproject.toml` alone in feature and bug-fix PRs. Releases happen in a separate PR because merging a version bump to `main` triggers the workflows that tag `vX.Y.Z`, create the GitHub release, and publish to the Comfy Registry once tests pass.
