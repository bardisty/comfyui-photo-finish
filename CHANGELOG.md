# Changelog

What changed in each Photo Finish release, newest first. Each release's [GitHub release page](https://github.com/bardisty/comfyui-photo-finish/releases) shows the same notes, with the list of merged pull requests under them. Releases before 0.3.1 are only on that page.

## 0.4.1: Face checks work on torch 2.16, and Smart Halation glows in each highlight's color

### Before you update

- **Smart Halation** now tints its glow with each highlight's own color by default. Saved workflows that don't set the new `glow_color` input, including copies of example 03 saved before 0.4.1, switch to the new look. To keep the old red-orange glow, set `glow_color` to `red-orange` or reload example 03, which now selects it.
- Everything else loads and runs as before.

### New

- **Smart Halation** adds a `glow_color` input. The default, `source color`, spreads each highlight's own color into the darker areas around it, so cool lights glow cool, nearby glows blend where they overlap, and white highlights stay neutral. Choose `red-orange` for the traditional film halation. See the [Smart Halation reference](https://github.com/bardisty/comfyui-photo-finish/blob/main/docs/nodes.md#smart-halation).

### Fixed

- **Face Identity Check** and **QA Gate** no longer fail on torch 2.16, which can't open the FaceNet weights file the way earlier versions did. The weights are still checked against their SHA-256 digest and read without running any code from the file. See the [security notes](https://github.com/bardisty/comfyui-photo-finish/blob/main/SECURITY.md).
- **Perspective Correct** no longer pulls an automatic crop inward on low-contrast rotated prints, where texture inside the photo could be mistaken for its edge.

## 0.4.0: Batch review, auto corner detection, and Color Only masks

### Before you update

- Reload examples 05, 06, 07, 09, and 11 if you want their new behavior:
  - **Examples 05, 06, and 09** now connect QA Gate to Web Export so the exported manifest records how each photo was approved.
  - **Example 07** now automatically crops each print off a flatbed scan, resumes a stopped batch where it left off, and records approvals in the manifest.
  - **Example 11** turns Color Only back on with the new edge fade for outpainted margins and also records approvals in the manifest.
- **Color Only** adds an `edge_transition` setting under its advanced inputs, with a default of `3`. Workflows saved in the ComfyUI interface before 0.4.0 pick up that default when you open them, so on any scan padded for outpainting, Color Only fades the scan's texture into the outpainted margins. Set `edge_transition` to `0` to keep the old look. API prompts saved before 0.4.0 aren't affected and continue to run as before.
- **QA Gate** now ties any image you load with **Load image…** to the current photo in a batch, so it won't carry over to the next photo. If a batch workflow saved before 0.4.0 already has a loaded image in QA Gate, that saved entry isn't tied to a photo yet, so clear it and load it again before running the batch. You also need to run a batch workflow once before clicking **Load image…** so QA Gate knows which photo the loaded image replaces.
- Everything else loads and runs as before because all of the new inputs are optional.

### New

- **Load Photo From Folder** adds an `only` setting to filter which photos in a folder get processed. Set `only` to `not finished` to skip photos that already have a finished `_2_after` file or a held `_2_review` file, so a stopped batch picks up where it left off. Set it to `held for review` to load only the photos that QA Gate held back (those with a `_2_review` file and no `_2_after` file yet) and send the newest saved review image for each photo to the new `held_take` output. Set the new `output_folder` input to match the `folder` setting on Output Names so the loader checks the right folder for saved results. In both modes, `index` still counts every photo in the folder, and a run on a skipped photo does nothing.
- **Example 12** adds a review workflow for photos that example 07 held back during a batch. It uses the new `held for review` mode to load each held photo along with its saved review image straight into QA Gate, so you can inspect the result, approve it, and write the final and web files without running the sampler again. See the [example 12 guide](https://github.com/bardisty/comfyui-photo-finish/blob/main/docs/examples.md#12-approve-held-photos-from-a-batch) for a walkthrough.
- **Perspective Correct** can now find a print's corners automatically. Set `corners_mode` to `auto: print` for a print on a flatbed scanner or a plain table, or choose `auto: photo inside mount` to find the photo on a cabinet card. After a run, the editor draws the detected corners in orange. When it can't find the corners clearly, it falls back to your manual handles and says why in the report. For flatbed scans, which have no camera perspective to recover, set `aspect_ratio` to `auto (average edge lengths)`. Example 07 now uses this setup with `auto: print`.
- **Color Only** now accepts hand-drawn masks when you want to override what the automatic damage detector keeps or replaces. Connect a mask to `repair_mask` to pull in the restoration's repair where the detector missed a stain or tear, and connect one to `protect_mask` to preserve the scan's own detail in areas you don't want changed, such as lace or a faint face. Protecting a face with `protect_mask` also keeps Color Only from replacing that whole face with the restoration. If Perspective Correct straightens the scan beforehand, route your masks through its new `mask` and `mask_2` inputs and outputs so they warp along with the photo and stay aligned.
- **Color Only** adds a third `color` option, `print tone (from the original)`, for black-and-white restorations of sepia or toned prints. Instead of turning the repaired photo neutral gray, it measures the original print's tint and keeps that tint across the result, including repaired areas.
- **Color Only** now fades a scan's grain and paper texture out near padded sides so outpainted margins join the scan without a visible seam. When the original image is padded for outpainting, the texture fades across `edge_transition` percent of the short side (default `3`, under advanced inputs).
- **QA Gate** and **Web Export** can now record how each photo was approved in the exported JSON manifest. Connect QA Gate's new `qa` output to Web Export's new `details` input to add a `qa` record with the approval state, each face's similarity score, and any reasons the photo was held. Every manifest now includes a `"schema": 1` field as well. See the [Web Export reference](https://github.com/bardisty/comfyui-photo-finish/blob/main/docs/nodes.md#web-export) for an example manifest.

### Fixed

- **QA Gate** no longer reuses an image loaded with **Load image…** for the next photo in a batch, where it was saved as the result under the new photo's name. When the next photo arrives, QA Gate now sets the earlier loaded image aside and checks the incoming image instead.
- **QA Gate** no longer reports "a face scores under" the threshold when it holds a photo for a missing or added face even though every scored face passed.
- **Perspective Correct** no longer keeps showing the previous photo in its straightened preview after you pick a new image.

## 0.3.1: Older API prompts validate again

### Before you update

- Nothing to do. Saved workflows and API prompts load and run as before.

### New

- **QA Gate** has `ok_above` and `check_above` under its advanced settings, so it colors face scores with the same thresholds as Face Identity Check. They default to Face Identity Check's defaults.
- The full example walkthroughs and the node reference moved out of the README into `docs/examples.md` and `docs/nodes.md`. The shorter README links to both.

### Fixed

- **Fibo Edit Prompt** and **Color Only** accept API-format prompts saved before their newer inputs existed (`claude_megapixels` and `output`, and `color`). Before, ComfyUI refused them with "Required input is missing".
