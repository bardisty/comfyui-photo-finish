# Contributing

Bug reports and pull requests are welcome. Most of the image-processing code is separate from the ComfyUI node wrappers, so you can run the test suite without installing ComfyUI.

For security issues, use [GitHub's private advisory form](https://github.com/bardisty/comfyui-photo-finish/security/advisories/new) instead of opening a public issue. See [SECURITY.md](SECURITY.md) for details.

## Repository layout

| Path | What's in it |
| --- | --- |
| `__init__.py` | ComfyUI entry point (`comfy_entrypoint` and `WEB_DIRECTORY`). |
| `photo_finish/` | ComfyUI node definitions (`finish.py`, `restore.py`, `pipeline.py`) and the Python/PyTorch modules behind them. |
| `js/` | Frontend scripts that ComfyUI serves directly as ES modules (`claude_settings.js`, `corner_pin.js`, `corner_warp.js`, `models.js`, `own_photo.js`, `qa_gate.js`, `queue_folder.js`, `run_info.js`, `samples.js`). |
| `example_workflows/` | Example workflows (`.json`), template thumbnails (`.jpg`), and sample photos in `example_workflows/media/`. |
| `docs/` | Detailed examples guide (`docs/examples.md`), node reference (`docs/nodes.md`), and documentation media in `docs/images/` (images are excluded from the registry package by `.comfyignore`). |
| `tests/` | Pytest and Hypothesis tests for the standalone modules, plus JavaScript checks for corner-pin geometry and QA Gate queue events. |
| `.github/comfyui-compat/` | Compatibility checks that run the pack against released ComfyUI and frontend builds. |

## Local setup

The test suite runs in any Python 3.10+ environment with PyTorch, NumPy, and Pillow. If you're setting up a fresh venv, install the CPU build of PyTorch. It's a fraction of the size of the default CUDA download and is all the tests need:

```sh
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install numpy pillow ruff "av>=16" "pytest>=8" "hypothesis>=6.100"
```

PyAV (`av`) enables the synthetic video and audio tests. They skip locally when PyAV is absent.

Node.js 22+ or Bun is optional locally. With either runtime on your `PATH`, `tests/test_corner_pin_parity.py` checks the editor preview against `photo_finish/perspective.py` and `tests/test_qa_gate.py` uses `tests/qa_gate.mjs` to exercise the gate during queue changes and reconnects. Pytest skips both checks locally without a runtime. CI requires them.

To test changes inside ComfyUI itself, such as node wiring or `js/` edits, clone or symlink this repo into `ComfyUI/custom_nodes/` and restart ComfyUI.

## Checks

Run these before opening a pull request. CI runs the same commands:

```sh
ruff check --select F,E9 __init__.py photo_finish tests .github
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

CI runs the tests on Python 3.10 and 3.13 on Linux, and on Python 3.13 on Windows. When a pull request changes the pack or its examples, CI also installs the package the Comfy Registry would get into real ComfyUI releases ([`comfyui-compat-tests.yml`](.github/workflows/comfyui-compat-tests.yml)): the newest one, with the frontend it pins and with the newest frontend, and the oldest one that `requires-comfyui` in `pyproject.toml` allows. [`comfyui-compat.yml`](.github/workflows/comfyui-compat.yml) runs the same tests once a day and keeps an issue open while they fail.

The required `checks` job passes only when all of these do. Pin GitHub Actions to full commit SHAs with the release tag in a comment. Dependabot keeps them up to date.

## Example workflows and media

`python .github/scripts/check_examples.py` checks every workflow in `example_workflows/*.json` for seven things:

- A matching `.jpg` template thumbnail next to the `.json` file.
- `properties.cnr_id` set on every Photo Finish (`photo-finish`) and MiniMax H3 Pro (`minimax-h3-pro`) node, so ComfyUI's missing-node dialog points to the right pack.
- Hugging Face download links in `properties.models` for any model files a node loads, so ComfyUI's missing-models dialog can download them.
- Favorited inputs (`extra.favoritedWidgets`) for the settings users are meant to change, on blue **Change:** nodes. Keep editable captions favorited on the red **Web Export** node.
- A sample in `extra.photo_finish_samples` for every **Load Image**, **Load Photo From Folder** and **Batch Status** node, shipped in `example_workflows/media/` (see below).
- Each text that describes the sample photo, such as known facts, a web caption or crop corners, in `extra.photo_finish_sample_text` with a short label. `js/own_photo.js` offers to clear those when someone loads their own photo. The entry repeats the text, so update both when you change it.
- No `null` where ComfyUI's workflow schema expects a value or no key at all, such as an output's `slot_index`, `floatingLinks`, `definitions` or `extra.reroutes`. The frontend reports those workflows as invalid when the template opens. Some tools that re-save a workflow write them back, so run the check after any bulk edit.

Edit the checked-in workflow JSON directly. Preserve the graph, widget values and layout when changing presentation. Use a **Start here** group and a Markdown note with numbered steps, linked sample files and guidance for other photos. For workflows with more than one node besides the note, include a legend table with an emoji and a written color name for each node color. Keep both copies of note text in sync.

Use green for temporary previews and comparisons, red for file writers, orange for samplers, black for model loaders and brown for notes. Leave other processing nodes at the default gray. The exact color pairs are in [.github/scripts/check_examples.py](.github/scripts/check_examples.py).

Sample photos go in `example_workflows/media/` and ship in the registry package. List each one in the example's `extra.photo_finish_samples`, and `js/samples.js` copies it into `ComfyUI/input/` when the example opens:

```json
"photo_finish_samples": [
 {"nodeId": 3, "widget": "image", "files": ["media/albuquerque_pennies_1974.jpg"]},
 {"nodeId": 2, "widget": "folder", "subfolder": "photo_finish_examples/shoebox", "files": ["media/shoebox/a.jpg", "media/shoebox/a.txt"]}
]
```

Without `subfolder`, the one file goes into `ComfyUI/input/` and the widget holds its name. With it, the widget holds the folder, and `files` lists everything in the source folder. A sample is copied only while its widget still names it, and never over an existing file. `check_examples.py` checks the lists against `example_workflows/media/`, and fails on a photo no example uses. Keep the photos small, since every install downloads them. Only add public-domain or permissively licensed photos, and credit them under **Photo credits** in [README.md](README.md). When adding an example or node, update its entry in [README.md](README.md) along with [docs/examples.md](docs/examples.md) or [docs/nodes.md](docs/nodes.md).

## Pull requests and releases

Write the PR title as a short summary of the change, like `fix: handle 16-bit grayscale TIFFs in Load Photo From Folder`. The GitHub release folds a list of merged PR titles under its notes.

Leave `version` in `pyproject.toml` alone in feature and bug-fix PRs. Releases happen in a separate PR because merging a version bump to `main` triggers [`release.yml`](.github/workflows/release.yml), which runs all of CI on that commit, publishes to the Comfy Registry, tags `vX.Y.Z` and creates the GitHub release.

### Releases

A release PR, titled `release: vX.Y.Z`, bumps `version` in `pyproject.toml` and adds a section for that version at the top of [CHANGELOG.md](CHANGELOG.md). A test fails while the version in `pyproject.toml` has no section, so the two always land together; `python .github/scripts/release_notes.py check` runs the same check on its own. The GitHub release's notes are that section, with GitHub's list of merged pull requests folded under it. The Comfy Registry gets only the section's summary paragraph, followed by a link to the GitHub release. To correct the notes later, edit the section in a pull request. Once it merges, the release page follows, for the current version only. The registry doesn't follow: after a version is published, its registry changelog can only be changed through the registry API.

If CI fails, nothing is released. Merge a fix, then run the Release workflow by hand from the Actions tab. When the failure comes from ComfyUI and not from this pack, choose "release without the ComfyUI tests" there. "Dry run" does everything except publish.

Published releases are immutable: their tag and files can't change, and a deleted version number can't be used again. The title and notes stay editable. To add a cover image, edit the release on GitHub and drag the image onto the first line of the notes, instead of attaching it as a release file. Later updates from `CHANGELOG.md` keep it.

The Comfy Registry scans every published file for text its malware rules match, comments and Markdown included, and flags the version on any match, whatever the code does. A flagged version stays flagged. `tests/test_registry_scan.py` fails on the patterns known to flag a release, so reword the line it names, and don't quote the pattern in the CHANGELOG either.

Write the section for people updating the pack: what they'll notice and what they have to do. Work from the bodies of the pull requests merged since the last release, `git diff --stat vPREVIOUS..HEAD`, and the example workflows that changed. Check the code when a pull request body and the code disagree. Don't copy pull request titles; GitHub's list already has them.

```markdown
## X.Y.Z: A few words on the main change

One short paragraph in plain text: the main change first, then anything people have to do when they update.

### Before you update

- What someone updating has to do: reload an example, download a model, rewire a node, or expect a changed default.
- When there's nothing to do, say so: "Nothing to do. Saved workflows load and run as before."

### New

- **Node Name** does something new. Name the input in code font, and say how to use it.

### Fixed

- **Node Name** no longer does the wrong thing.
```

- The summary paragraph is required. It's the version's changelog on the Comfy Registry, which shows it as plain text in one paragraph and cuts it to about two lines in its version list. So put the main change in the first sentence, keep it under 500 characters, and leave out Markdown: write node and input names without bold, code font or links. The check fails on a missing summary, Markdown, a second paragraph, or more than 500 characters.
- `### Before you update` is required, and the check fails without it. Leave out New or Fixed when there's nothing to put in it.
- Start each bullet with the node's name in bold. Say what users see, not how the code changed.
- One bullet per node or feature, however many pull requests touched it.
- Leave out fixes for bugs no release had, and changes users don't see, such as tests, CI and refactors.
- Name examples by number. List an example under "Before you update" only when reloading it changes what it does.
- Aim for about ten bullets.
- The words after the version go into the release title (`vX.Y.Z: ...`), which shows in the release list and in GitHub's notification email.
- Write links as full URLs. Relative links in `CHANGELOG.md` break on the release page.
- Inside a section, use `###` and `####` headings. The next `##` heading ends the section.
