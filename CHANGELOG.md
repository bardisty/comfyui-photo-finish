# Changelog

What changed in each Photo Finish release, newest first. Each release's [GitHub release page](https://github.com/bardisty/comfyui-photo-finish/releases) shows the same notes, with the list of merged pull requests under them. Releases before 0.3.1 are only on that page.

## 0.4.0: Batch review, auto corners and Color Only masks

### Before you update

- Reload examples 05, 06, 07, 09 and 11 to get what's new in them. In 05, 06 and 09, Web Export's manifest now records how QA Gate approved the photo. 07 crops each print off a flatbed scan, picks up a stopped batch where it left off, and records approvals too. 11 has **Color Only** on again, with the new edge fade.
- **Color Only** has a new `edge_transition` setting (default 3). Workflows saved in the UI before 0.4.0 get the default when they load, so a padded original now fades the scan's texture into the outpainted margins. Set it to 0 to keep the old look. API prompts saved before 0.4.0 run as before.
- **QA Gate** in a batch: an image loaded with **Load image…** in a workflow saved before 0.4.0 isn't tied to a photo, so clear it and load it again. In a batch, **Load image…** now waits until the workflow has run once.
- Everything else loads and runs as before: the new inputs are optional.

### New

- **Load Photo From Folder** has an `only` setting. `not finished` skips photos that already have a `_2_after` or `_2_review`, so a stopped batch picks up where it left off. `held for review` loads only the photos QA Gate held back, with their newest saved take on the new `held_take` output. Set `output_folder` to Output Names' folder. `index` still counts every photo, and a skipped photo's run does nothing.
- **Example 12** is the review pass for example 07. It loads each held photo with its saved take straight into QA Gate, so you approve it and write the final and web files without sampling again. See the [guide](https://github.com/bardisty/comfyui-photo-finish/blob/main/docs/examples.md#12-approve-held-photos-from-a-batch).
- **Perspective Correct** can find corners by itself. Set `corners_mode` to `auto: print` for a print on a flatbed scan or a plain table, or `auto: photo inside mount` for the photo on a cabinet card. The editor shows the corners it found in orange. When it isn't sure, it uses your handles and says so. For flatbed scans, set `aspect_ratio` to `auto (average edge lengths)`. Example 07 uses `auto: print`.
- **Color Only** takes hand-drawn masks. `repair_mask` takes the restoration's repair where the damage detector missed a stain or tear. `protect_mask` keeps the scan's own detail where it shouldn't change, such as lace or a faint face, and stops a protected face from being taken whole. If Perspective Correct straightens the scan, run the masks through its new `mask` and `mask_2` inputs so they stay lined up.
- **Color Only** has a third `color` option, `print tone (from the original)`. A black-and-white repair keeps a sepia or toned print's own tint instead of turning neutral gray.
- **Color Only** fades the scan's grain and paper texture out near padded sides, over `edge_transition` percent of the short side, so outpainted margins no longer leave a seam.
- **QA Gate** and **Web Export** record how each photo was approved. Connect QA Gate's new `qa` output to Web Export's new `details` input. The manifest then gets a `qa` record: the approval state, each face's score, and why the photo was held. Every manifest now carries a `"schema": 1` field. See the [node reference](https://github.com/bardisty/comfyui-photo-finish/blob/main/docs/nodes.md#web-export).

### Fixed

- **QA Gate** no longer passes an image loaded with **Load image…** on to the next photo of a batch, which saved it as that photo's result under its name. On the next photo it now sets the image aside and checks the incoming one.
- **QA Gate** no longer says "a face scores under" the threshold when a face is missing or added and every face it scored passes.
- **Perspective Correct**'s straightened preview no longer shows the previous image after you pick a new one.

## 0.3.1: Older API prompts validate again

### Before you update

- Nothing to do. Saved workflows and API prompts load and run as before.

### New

- **QA Gate** has `ok_above` and `check_above` under its advanced settings, so it colors face scores with the same thresholds as Face Identity Check. They default to Face Identity Check's defaults.
- The full example walkthroughs and the node reference moved out of the README into `docs/examples.md` and `docs/nodes.md`. The shorter README links to both.

### Fixed

- **Fibo Edit Prompt** and **Color Only** accept API-format prompts saved before their newer inputs existed (`claude_megapixels` and `output`, and `color`). Before, ComfyUI refused them with "Required input is missing".
