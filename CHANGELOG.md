# Changelog

What changed in each Photo Finish release, newest first. Each release's [GitHub release page](https://github.com/bardisty/comfyui-photo-finish/releases) shows the same notes, with the list of merged pull requests under them. Releases before 0.3.1 are only on that page.

## 0.3.1: Older API prompts validate again

### Before you update

- Nothing to do. Saved workflows and API prompts load and run as before.

### New

- **QA Gate** has `ok_above` and `check_above` under its advanced settings, so it colors face scores with the same thresholds as Face Identity Check. They default to Face Identity Check's defaults.
- The full example walkthroughs and the node reference moved out of the README into `docs/examples.md` and `docs/nodes.md`. The shorter README links to both.

### Fixed

- **Fibo Edit Prompt** and **Color Only** accept API-format prompts saved before their newer inputs existed (`claude_megapixels` and `output`, and `color`). Before, ComfyUI refused them with "Required input is missing".
