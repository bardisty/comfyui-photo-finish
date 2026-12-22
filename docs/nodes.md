# Node reference

[Photo Finish](../README.md)&emsp;[Workflow gallery](examples.md#workflow-gallery)&emsp;[Sampling benchmarks](#fibo-fast-sampling)&emsp;[Face model downloads](#face-model-downloads)

## Node index

| [Finishing](#finishing) | [Restoration](#restoration) | [Pipeline](#pipeline) |
| --- | --- | --- |
| [Smart Color Balance](#smart-color-balance) | [Perspective Correct](#perspective-correct) | [Load Photo From Folder](#load-photo-from-folder) |
| [Smart Tone](#smart-tone) | [Describe Scene Colors](#describe-scene-colors) | [Output Names](#output-names) |
| [Smart Saturation](#smart-saturation) | [Fibo Edit Prompt](#fibo-edit-prompt) | [QA Gate](#qa-gate) |
| [Smart Halation](#smart-halation) | [Fibo Fast Sampling](#fibo-fast-sampling) | [QA Video Gate](#qa-video-gate) |
| [Smart Grain](#smart-grain) | [Color Only](#color-only) | [Web Export](#web-export) |
|  | [Face Identity Check](#face-identity-check) | [Run If](#run-if) |
|  |  | [Batch Status](#batch-status) |
|  |  | [Reuse Restoration](#reuse-restoration) |

Search this page for a node or input name. In ComfyUI, hover over an input or output for its tooltip. Defaults below apply to freshly added nodes. The [example workflows](examples.md) include their own presets.

## Finishing

Use the nodes you need in this order. Each measures the incoming image, adjusts it toward a target and reports what changed. Resize before **Smart Grain** so the texture matches the final print size.

![The five finishing nodes chained after Load Image, each showing its settings and the report from a run on a photo of a woman at a cafe](images/node_finishing.webp)

### Smart Color Balance

Remove a lighting cast or compensate for aging dyes. The node reads the most neutral pixels and applies white-balance gains in linear light. If even those pixels carry real color, as in grass and sky, it reduces the correction.

| Input | Default | What to adjust |
| --- | --- | --- |
| `mode` | `white balance` | Use `faded color print` for casts that differ between shadows and highlights. |
| `strength` | `0.7` | Set to `0` to leave the cast or `1` to neutralize it fully. |
| `max_gain` | `1.25` | Limit the gain on any one channel if the correction shifts colors too far. |

In [example 01](examples.md#01-restore-the-color-of-a-faded-color-photo), `faded color print` moves each channel's black and white endpoints toward the three-channel average before white balancing. Keep the default for naturally strong colors such as sunsets.

### Smart Tone

Set black and white points with a smooth roll-off that preserves hue and chroma. The node measures the 0.5th and 99.5th percentiles of OKLab lightness. In [example 01](examples.md#01-restore-the-color-of-a-faded-color-photo), it moves the slide's blacks from 0.16 to 0.10 and its whites from 0.86 to 0.91.

| Input | Default | What to adjust |
| --- | --- | --- |
| `black_point` | `0.06` | Lower for deeper blacks. Zero is pure black. |
| `white_point` | `0.95` | Raise for brighter whites. One is pure white. |
| `strength` | `0.6` | Control how far both points move toward their targets. |
| `max_stretch` | `1.4` | Limit contrast gain to avoid amplifying noise in low-contrast photos. |

### Smart Saturation

Match the colorfulness of an album using the 90th percentile of OKLab chroma. Boosts favor muted colors and protect skin. Cuts affect vivid colors most. Nearly monochrome photos stay untouched.

| Input | Default | What to adjust |
| --- | --- | --- |
| `target` | `0.12` | Try `0.08` for muted colors or `0.16` for vivid ones. |
| `reference` | Unconnected | Connect a finished photo to use its colorfulness in place of `target`. |
| `strength` | `0.85` | Set to `1` to apply the full adjustment within the gain limits. |

<details>
<summary>Gain limits, skin tones and monochrome detection</summary>

| Input | Default | What to adjust |
| --- | --- | --- |
| `max_boost` | `1.25` | Cap the gain on muted photos. |
| `max_cut` | `0.5` | Set the lowest allowed gain. The default allows up to a 50% cut. |
| `vibrance` | `0.5` | Reduce to `0` for uniform changes across colors. |
| `skin_protect` | `0.6` | Raise to hold back skin tones during boosts. |
| `mono_threshold` | `0.035` | Leave photos below this colorfulness unchanged. |

</details>

### Smart Halation

Spread light beyond the edges of bright highlights. With `source color`, cyan lights cast cyan, warm lights cast warm and whites stay neutral. Overlapping glows mix. Photos without bright highlights get no glow.

| Input | Default | What to adjust |
| --- | --- | --- |
| `glow_color` | `source color` | Choose `red-orange` for the film effect in [example 03](examples.md#03-finish-a-generated-image). |
| `strength` | `0.35` | Control glow intensity. Zero turns it off. |
| `radius` | `0.8` | Set the spread as a percentage of the short side so it scales with resolution. |
| `threshold` | `0.97` | Raise the luminance percentile to isolate the brightest lights. |
| `floor` | `0.45` | Set the minimum linear brightness for a glow source. |

### Smart Grain

Add grain mainly in the midtones. The node measures fine noise in the flattest areas and adds only what's missing. It sizes the grain in millimeters so a preview and a high-resolution final match at print scale.

| Input | Default | What to adjust |
| --- | --- | --- |
| `film_format` | `35mm` | Choose `medium format (6x7)` or `large format (4x5)` for finer grain relative to the frame. |
| `iso` | `200` | Higher speeds from `100` to `1600` give larger, stronger grain. |
| `amount` | `1.0` | Multiply the strength for the chosen ISO. Zero turns grain off. |
| `color_amount` | `0.08` | Control color grain relative to monochrome grain. |
| `seed` | `0`, fixed | Change the pattern or keep it fixed across reruns and approvals. |
| `account_for_existing` | On | Turn off to add the selected amount regardless of existing noise. |

[Back to the node index](#node-index)

## Restoration

### Perspective Correct

New nodes use `auto: print` and find the corners on their own. Saved workflows keep their selected mode. Older workflows and API prompts that omit `corners_mode` use `manual`.

Connect **Load Image** directly to see the photo before you run. In an auto mode, the editor then also shows the crop: orange lines where the run will cut, and the straightened photo under the settings. It takes a moment after you pick a photo. With another input node, run once to see both. To choose the crop yourself, switch to `manual` and drag the four handles. **Reset** returns the handles to the full frame.

To adjust a crop that an auto mode found, press **Use these corners**. It switches to `manual` and puts the handles on the found corners, so you only move the one that's off. The button appears when the photo comes straight from Load Image. In a batch, manual corners would crop every photo the same way.

The handles stay where they are when Load Image picks another photo, so a re-scan with the same framing keeps its corners. In `manual` mode, an amber line under the editor says when the corners were set on a different file. It goes when you drag a handle or press **Reset**. A workflow saved with 0.4.1 or earlier has no record of the file, so the line can only appear once you've dragged a handle, moved one with the arrow keys or pressed **Reset** on the photo the corners belong to.

<p align="center">
  <img src="images/corner_pin.webp" width="720" alt="Setting the four corners inside a frame and previewing the straightened print">
</p>

| `corners_mode` | When to use it | How to set up the crop |
| --- | --- | --- |
| `manual` | [Framed phone photos](examples.md#04-straighten-a-phone-photo-of-a-framed-print) or prints whose borders you want to keep | Put the handles on the corners you want. A wall and frame rarely give a flat background. |
| `auto: print` (default) | A loose print on a scanner lid or plain table, or a scan with white trim | For angled prints, keep a flat background visible all around. For tightly cropped scans, the node can remove thin or stained margins even when only two sides have trim. |
| `auto: photo inside mount` | [Cabinet cards](examples.md#02-restore-and-colorize-a-cabinet-card) | Finds the card first, then the photo against its mount. On an already cropped card, the full frame counts as the card. If the photo is unclear, the crop uses the card corners. |

**For a phone shot**, leave `aspect_ratio` on `auto (recover from perspective)`. It estimates the original proportions and snaps to `1:1`, `5:4`, `4:3`, `7:5`, `3.5x5` or `3:2` within 2.5%. A fixed ratio follows the orientation of the corners.

**For flatbed scans**, use `auto (average edge lengths)` as in [example 07](examples.md#07-restore-a-shoebox-of-photos). Trying to infer perspective from a flat scan can turn small corner errors into visible stretching. Increase `margin` from `0` to retain an extra fraction of each side.

<details>
<summary>Detected corners, fallback behavior and batch sizes</summary>

On every run, the node reads the background color at the frame border for each image, outlines the region that differs and fits the four sides at full resolution. It crops just inside the edges so small waves in the paper don't leave strips of background.

If neither a print nor a card stands out against a uniform background, both auto modes check each side of the scan separately. The node needs at least two straight edges. A clear edge on one side lets it pick up a fainter one on an adjacent side, such as white trim against a pale sky. It keeps the full extent of any side without a detected edge. The report says `print found along the scan margins`.

Orange lines marked *detected* show the crop above the straightened preview, before the run for a photo in Load Image and after it for any other. Detection leaves your saved handles editable and unchanged. The next photo gets its own detection.

If detection is uncertain, the node falls back to your handles or the full frame if you never moved them. The report explains why, for example `auto: no flat background around the edges, used the saved corners`. Expect this for an already cropped scan, a white print on a white lid or a print that runs off the edge.

Images in one batch share the first output's size. The node resizes small discrepancies and reports them. Very different shapes stop the batch to avoid stretching. Use [Load Photo From Folder](#load-photo-from-folder) to handle those prints one at a time.

</details>

<details>
<summary>Keep drawn masks aligned through a crop</summary>

Route masks painted on Load Image through `mask` and `mask_2`. Connect the matching outputs to [Color Only](#color-only)'s `repair_mask` and `protect_mask`. Each mask gets the same detected or fallback corners, margin, output size and batch resize as its image.

One mask applies to the whole batch. A batch of masks pairs with the images in order. A different-sized mask stretches to fit first and the report notes it. Missing or empty inputs, including Load Image's unpainted placeholder, produce empty masks at the output size.

</details>

### Describe Scene Colors

For a model that accepts plain text, connect the cropped photo and a local vision model from **Load CLIP**. Append `scene_prompt` to your main prompt. For Fibo 2, [Fibo Edit Prompt](#fibo-edit-prompt) handles these checks internally.

The node keeps setting colors such as blue sky, green lawn and clear water. It filters out people, animals, clothing, painted surfaces and vehicles.

| Input | Default | What to adjust |
| --- | --- | --- |
| `verify` | On | Confirm sky, clouds, water and snow with a yes/no check before keeping them. |
| `detect_borders` | On | Detect flat **Pad Image** margins and add an outpainting instruction. |
| `megapixels` | `0.5` | Set the size of the image sent to the local vision model. |
| `max_phrases` | `6` | Limit the color descriptions, largest areas first. |

### Fibo Edit Prompt

Write a structured JSON (VGL) caption describing the finished photo and a short edit instruction for Fibo 2. Connect the photo as it will reach Fibo. The local default uses a vision model from **Load CLIP** and keeps the image on your machine.

<p align="center">
  <img src="images/node_fibo_edit_prompt.webp" width="468" alt="Fibo Edit Prompt node on the local provider, with image and clip inputs, the known_facts and instruction boxes, and its advanced settings shown">
</p>

| Input | Default | What to adjust |
| --- | --- | --- |
| `provider` | `local (Qwen via clip)` | Choose `claude` to use the Anthropic API. Its settings (`claude_model`, `claude_model_custom`, `claude_effort` and `claude_megapixels`) appear on the node when you do. See the setup below. |
| `claude_model` | `claude-sonnet-5-6` | Choose a Claude model. On the eight sample prints, Sonnet 5.6 cost about 2 cents a photo and was about as accurate as Opus 5.5 at 4 cents. Opus 5.6 was the most accurate, at about 5 cents. Haiku 5.5 cost a tenth of a cent, but three of its eight captions left out clothing or other fields. The report gives each run's cost. Claude Opus 5.6 and Claude Fable 5.2 need an account with Anthropic's standard 30-day data retention. Under zero data retention they return an error unless Anthropic has approved your organization. |
| `known_facts` | Empty | Override guesses about people, objects, colors or era. See [example 06](examples.md#06-restore-a-damaged-family-photo). |
| `instruction` | Built-in | Explain what should change, such as how to continue each edge in [example 11](examples.md#11-extend-a-tightly-cropped-photo). |
| `subject_detail` | `auto` | Describe portraits closely and groups or distant people more generally. Too much detail can make Fibo invent extra people. |
| `verify` | On | Check for sky, clouds, water and snow unless `known_facts` already mentions them. |
| `detect_borders` | On | Detect flat padding and ask Fibo to extend the scene into it. |
| `megapixels` | `0.6 MP` | Raise for more detail in local prompts at the cost of time and VRAM. |
| `claude_megapixels` | `2 MP` | Raise to about `3.58 MP` for more detail at the cost of more input tokens. |
| `output` | `color` | Choose `black and white` for grayscale descriptions and repairs. Built-in instructions switch automatically. Custom instructions stay as written. See [example 09](examples.md#09-restore-a-damaged-photo-without-colorizing-it). |

#### Claude API key setup

Setting `provider` to `claude` sends the prompt and a resized copy of the photo to the Anthropic API and may incur charges. The node uses the first available credential in this order.

1. `ComfyUI/user/anthropic_api_key.txt`
2. `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` in ComfyUI's environment (restart ComfyUI after setting an environment variable so it picks up the change)
3. An `ant auth login` profile

API keys are never saved into workflows or image metadata.

### Fibo Fast Sampling

Place **Fibo Fast Sampling** between **Load Diffusion Model** and **KSampler**. Set the step count in **KSampler**. The presets assume one model evaluation per step, as in Euler. With multi-evaluation samplers such as Heun, the acceleration windows end earlier because each evaluation advances the counter. The node reports preset ranges as percentages and calculates the step indices when sampling starts. CFG optimizations start at 8 steps and velocity forecasting starts at 12.

The speed estimates below come from a 50-step benchmark on an RTX 5080. The default `balanced` preset cut a 3.4 MP render from about 6 minutes 15 seconds to 2 minutes 20 seconds with no visible quality loss on the test images.

| Preset | Approximate speedup | When to use it |
| --- | --- | --- |
| `balanced` (default) | 2.6× | Start here for most restorations. |
| `strict` | 2.0× | Stay closer to the stock result at your chosen step count. |
| `fast` | 3.5× | Try variations quickly when sparse attention is available. |
| `off` | 1.0× | Pass the model through unchanged for a baseline comparison. |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/fibo_fast_benchmarks_dark.png">
  <source media="(prefers-color-scheme: light)" srcset="images/fibo_fast_benchmarks_light.png">
  <img width="960" alt="Fibo 2 on RTX 5080. Strict clears 45 dB on both photos at 1.98x and 1.97x speed. Balanced reaches 2.68x at 49.38 dB and 2.74x at 44.79 dB. Fast reaches 3.47x and 3.63x below 45 dB. Skipping 61 of 100 CFG passes saves work across all CUDA stages." src="images/fibo_fast_benchmarks_dark.png">
</picture>

<details>
<summary>How the sampler reduces model passes</summary>

During the smooth middle steps, the sampler forecasts flow velocity across noise levels and reuses the CFG guidance difference on alternating passes, then skips the negative pass during low-noise refinement. After the first 20% of steps, `fast` enables sparse attention while keeping the text's gist tokens dense to preserve colors.

</details>

### Color Only

Connect the full-resolution scan to `original` and the restoration to `colorized`. Color Only takes color and broad shading from the restoration, then brings back facial features, hair and texture from the scan. Compare the eyes in [example 08](examples.md#08-keep-the-original-faces-in-any-restoration).

![The boy's original face, Fibo 2 redraw and Color Only result with the scan's detail](images/any_restoration.jpg)

| Input | Default | What to adjust |
| --- | --- | --- |
| `detail_size` | `1.0` | Detail finer than this percentage of the short side comes from the scan. Lower it if too much paper texture returns. |
| `original_detail` | `1.0` | Blend from all original fine detail at `1` to all restored detail at `0`. |
| `remove_damage` | Off | Use repaired detail for dust, scratches, cracks and flaking. Inspect the `damage` mask to see what changed. |
| `damage_sensitivity` | `1.0` | Raise to detect fainter damage when `remove_damage` is on. Try `1.5` on a badly flaked print. |
| `color` | `from the colorized image` | For [black-and-white repairs](examples.md#09-restore-a-damaged-photo-without-colorizing-it), choose `none (black and white)` for neutral gray or `print tone (from the original)` for a tinted print. |
| `edge_transition` | `3.0` | Fade scan texture over this percentage of the short side near padded edges. Use `0` to disable the fade. |

In [example 02](examples.md#02-restore-and-colorize-a-cabinet-card), automatic alignment finds the restoration's frame in the scan. It handles downscaling, stretching and center crops. Guided filtering in OKLab upsamples the color while keeping it inside edges.

The `details` output records what the result took from the restoration, including where it replaced whole faces. Connect it to `color_only` on [QA Gate](#qa-gate) to inspect those faces and on [Web Export](#web-export) to save the details in the manifest.

<details>
<summary>Repair a missed scratch or protect original detail</summary>

The detector requires stronger evidence near eyes to protect catchlights. When most of a face is missing, it takes the whole face from the restoration. It checks each face before expanding any repairs, so a nearby repair can't trigger a whole-face replacement. Paint masks on the image connected to `original` to refine the result.

| Mask | Where to paint |
| --- | --- |
| `repair_mask` | Missed damage where you want the restoration's detail. This also works with `remove_damage` off. |
| `protect_mask` | Texture to keep, such as lace or a faint face. Protection overrides the detector and `repair_mask`. Protected areas count as intact, which prevents a protected face from being replaced wholesale. |

Masks follow the scan's alignment and their edges are feathered. The `damage` output shows the combined mask.

- **To avoid running the restoration again**, paint on a second **Load Image** that holds the saved `_1_before` crop, and connect its `MASK` straight to Color Only. [Example 06](examples.md#06-restore-a-damaged-family-photo) has the steps. The two ways below also work, but every change to the mask reruns the restoration.
- On an unchanged scan, use the **Load Image** mask editor.
- If [Perspective Correct](#perspective-correct) straightens the scan, pass the masks through its matching `mask` and `mask_2` inputs and outputs.
- If **Pad Image** extends the scan, save and reload the padded image and draw on that. A different-sized mask stretches to fit `original` and the report notes it.

</details>

<details>
<summary>Preserve sepia, split tones and the tint of repaired areas</summary>

With `print tone (from the original)`, the node measures the tint of intact paper at each lightness. It skips damage, `repair_mask` and padded bands. Applying the tint by the result's lightness keeps repairs and new margins consistent with their surroundings.

The report describes the strongest tint, for example `print tone: warm, a +0.005 b +0.036 in the midtones`. A `split` report means another range has a distinct tint, such as brown shadows and greenish whites. One curve covers the entire print, so a yellowed inset takes the main tint. A gray scan stays gray.

Leave out Smart Color Balance and Smart Saturation afterward. The first would neutralize the tint and the second would shift its strength.

</details>

<details>
<summary>Blend texture at outpainted edges</summary>

Padded bands come from the restoration. Near each padded side, `edge_transition` fades the grain and paper texture to avoid a seam. Unpadded sides stay untouched. The `damage` output excludes this fade.

With `remove_damage` on, a face near a padded side keeps the scan's detail up to the edge, and the report notes it. Protect other details like lettering or a hand with `protect_mask`. Workflows saved in the UI before 0.4.0 load with the default of `3`. Set it to `0` for the earlier look. See [example 11](examples.md#11-extend-a-tightly-cropped-photo).

</details>

### Face Identity Check

Connect the cropped scan to `original` and the finished photo to `result`. The node compares grayscale FaceNet embeddings so colorization alone doesn't count as a change. It returns `annotated`, `lowest_similarity` and `report`.

| Box color | Default similarity | Meaning |
| --- | --- | --- |
| Green | 0.80 or higher | Likely the same person. |
| Yellow | 0.65 to below 0.80 | Check the face against the scan. |
| Red | Below 0.65 | The face likely changed. |

Adjust `ok_above` and `check_above` to move the thresholds. The default `min_face` is 96 pixels in the original. Harmless changes such as JPEG compression scored `0.82` to `1.0` in testing.

Face Identity Check and QA Gate compare the full scores. Labels show extra digits near a threshold so you can tell `0.799` from `0.801`. A label like `<0.80` means the score falls just below the threshold even though it rounds to `0.80`.

**Read the report alongside the score.** A missing or newly added face sets `lowest_similarity` to `0`. With nothing to judge it returns `1`. [QA Gate](#qa-gate) still holds unscored photos in an automatic batch.

#### Face model downloads

- **Detection** uses Kornia's YuNet detector. It downloads from GitHub on first use, including Fibo Edit Prompt with `subject_detail` on `auto` and Color Only with `remove_damage` enabled.
- **Comparison** in Face Identity Check and QA Gate uses FaceNet (`InceptionResnetV1`) from [facenet-pytorch](https://github.com/timesler/facenet-pytorch) (MIT code). On first comparison the node downloads the weights (about 110 MB) from the facenet-pytorch release, verifies the SHA-256 checksum and caches them in `models/facenet/` under ComfyUI.

> [!WARNING]
> The FaceNet weights were trained on the VGGFace2 dataset, which is licensed for non-commercial research only. Check whether those terms fit your use case before using face scoring commercially.

[Back to the node index](#node-index)

## Pipeline

### Batch Status

Open [Example 07b](examples.md#07b-check-batch-status) or add **Batch Status** to an empty workflow. Set `folder` to the input scans and `output_folder` to the batch output folder from [Example 07](examples.md#07-restore-a-shoebox-of-photos). Both default to `photo_finish_examples/shoebox`. Press **Run** once. No connections or models are needed. Checking files leaves the photos, results and review order untouched.

The node shows totals and a line for every scan. Photos that are awaiting review, marked for retake, damaged or mismatched come first. The rest follow in the same order as [Load Photo From Folder](#load-photo-from-folder). The number in brackets is the loader's `index`. Drag the node taller to see more of a long list. The `report` output carries the same text. Press **Run** again to refresh.

| Status | What to do |
| --- | --- |
| Finished | A readable `_2_after` exists. Check any web export warning separately. |
| Awaiting review | Open [Example 10](examples.md#10-approve-held-photos-from-a-batch) to inspect the newest held take. |
| Marked for retake | You chose **Mark for retake** in Example 10. Press **Queue folder** in Example 07 to restore the scan again. |
| Unprocessed | Press **Queue folder** in Example 07 to restore the scan. |
| Damaged | Check the named file. Repair an unreadable input scan. Resume Example 07 to regenerate a damaged result. |
| Mismatched | Check both folders. The scan differs from the one recorded for these results, or the fingerprint is invalid. Use a separate output folder for a different album. |

**Unverified source** means there is no fingerprint to compare. Check older batches by hand, especially when reusing filenames. Each photo counts once, under one status. The unverified count and web warnings can overlap those totals.

For finished photos, the node checks the standard `web/` manifest and opens the before and after images. If the manifest lists a video, it also checks the poster and that the MP4 exists and has data. If your workflow omits Web Export, you can ignore missing web files.

### Load Photo From Folder

Load one photo per run in alphabetical order. **Queue folder** queues a run for each photo, without a batch count to set or ComfyUI's limit of 100. With `only` on `not finished`, it checks the saved files first and queues just the photos that still need a run. Press it again to resume, or after you add scans. Photos it already has in the queue stay out. It ignores `index` and leaves it as it was. If you open another workflow while it's still queueing, it stops there, and pressing the button again queues the rest.

**Run** loads the photo at `index`, which goes up by one after each run. To review saved takes, use the [review queue](#review-a-batch) and press **Run** once. If a photo has a matching `.txt` file, connect `notes` to [Fibo Edit Prompt](#fibo-edit-prompt)'s `known_facts` to pass along the text.

Put facts about every photo in a file named `_folder.txt` in the same folder. Its text comes before each photo's own notes, and the report names the files it used. Keep to what's true of the whole album, such as the place, the period or the event: "two women" would be added to every photo. With [Reuse Restoration](#reuse-restoration), a change in this file makes a new restoration for each photo.

To resume a batch or review held photos, set `output_folder` to the `folder` used by [Output Names](#output-names). Examples 07 and 10 feed both from one string node, so they can't drift apart. Connect both `photo_name` and the original image to Output Names so both nodes derive the same name. If removing accents and non-ASCII characters leaves no letters or digits in the stem, as with `写真.jpg`, the image normally supplies the name.

| `only` | Which photos run |
| --- | --- |
| `every photo` (default) | All photos, including previously saved results. |
| `not finished` | Skip a photo if it has a readable `_2_after` or its newest `_2_review` opens. Run it again if you chose **Mark for retake** for that take. Press **Queue folder** to resume [example 07](examples.md#07-restore-a-shoebox-of-photos). |
| `held for review` | Check the photo at `index`. Load its newest `_2_review` take if it has no readable `_2_after` file. Older workflows keep this behavior. |
| `review queue` | Go directly to the next held photo, ignoring `index`. Connect `review` to QA Gate's `review` input as in [Example 10](examples.md#10-approve-held-photos-from-a-batch). |

Outside the review queue, the index counts every photo, including skipped files, so the count stays stable as other photos finish. The report explains skips, for example `photo 3 of 4: two_women_miaoli_1940s.jpg, already finished, skipped`.

When reviewing a batch, connect `held_color_only` to `color_only` on QA Gate and Web Export. It reads the repair record from the newest held PNG and checks that it belongs to those pixels. Older files, edited takes and saves without PNG metadata can still be reviewed without markers.

In both review modes, `review_original` provides the matching `_1_before` crop when `has_saved_crop` is true. Otherwise it provides the input scan. The first `IMAGE` output always stays uncropped so [Output Names](#output-names) can identify the scan consistently.

When two filenames would share an output folder, such as `Family.jpg` and `family.png`, the loader adds a short suffix to each `photo_name` and shows it in the report. It does the same when several names have no usable letters or digits. The suffix comes from the full filename, so changing the order of the batch keeps each photo paired with its results. Notes still use the original filename.

The loader leaves old results in the shared folder and ignores them while the names conflict. Run those photos again to save separate results. Keep the same input files together when resuming a batch. Adding or removing a conflicting filename can change which folders the loader checks.

**Matching the source scan.** With both the loader's first `IMAGE` output and `photo_name` connected directly to [Output Names](#output-names), the node records a fingerprint in `.photo-finish-source.sha256` in each new photo folder. Keep this file with the results. It records the oriented pixels before cropping, including 16-bit scan detail. A copy of the same scan still matches in another folder.

If a different scan uses that name, `not finished` and `held for review` stop that photo and report the mismatch. The review queue checks the source only for photos awaiting review and skips mismatches. Use [Batch Status](#batch-status) to check the whole folder, including finished photos. Output Names also checks before returning save paths for a retake. Check the folder settings or choose a new output folder. Older results without a fingerprint still use filename matching and appear as unverified. A verified crop matches the saved take and by itself cannot identify the source scan.

<details>
<summary>Resuming a batch and replaying a photo</summary>

In `not finished` mode, **Run** checks the saved files each time, even if ComfyUI still has that photo cached. A readable `_2_after` marks the photo finished. Otherwise, only the newest `_2_review` counts. If that file is damaged, [Example 07](examples.md#07-restore-a-shoebox-of-photos) generates a new take and keeps the damaged file.

If Web Export fails before the photo is saved, fix the export settings and reset `index` to the same photo. Keep the seed and restoration settings unchanged. ComfyUI can reuse the cached restoration while the photo is still unfinished, and [Reuse Restoration](#reuse-restoration) loads the saved one after a restart. This works with a typed `output_folder` or a shared String node as in Example 07. A new finished or held result still causes a skip.

**Approve & continue** and **New seed & run** replay the photo shown in QA Gate. Steps that ComfyUI no longer has in its cache run again, except a restoration that [Reuse Restoration](#reuse-restoration) saved. If the run itself is gone, for example after a restart, use [Example 10](examples.md#10-approve-held-photos-from-a-batch) to approve a saved take or mark it for retake.

**API clients** can omit `batch_run` on the loader for normal runs and retries. To approve a take from the cache, send a unique `batch_run` string such as a UUID with the original `not finished` prompt and reuse it only for that take's replay. Reusing the key can bypass the saved-file check. The editor reserves keys beginning with `resume-`.

The review queue checks the saved files on each run, including when you click **Approve & continue**. The indexed `held for review` mode also checks on every run, whether the output folder is typed in or connected. Steps between the loader and the gate, such as Perspective Correct, may run again.

</details>

### Output Names

Connect the outputs to save nodes' `filename_prefix` inputs. Each photo gets its own `<folder>/<photo>/` directory under ComfyUI's output folder. The default `folder` is `photo_finish`.

While `photo_name` matches the file in **Load Image**, it changes when you pick another photo, so `wallin-family-1907` becomes `img-1234` for `IMG_1234.jpg`. A name you type yourself stays, and painting a mask on the photo doesn't change it. An empty name stays empty and gives a code made from the picture.

<p align="center">
  <img src="images/node_output_names.webp" width="428" alt="Output Names node with its ten filename outputs, photo_name and folder fields, and the folder it reported">
</p>

| Output | Where it goes |
| --- | --- |
| `before`, `after` | The cropped scan and finished photo at the top level. |
| `video_frame`, `video`, `video_upscaled` | The starting frame, draft and final clip at the top level. |
| `review` | A held take with the `<photo>_2_review` prefix. |
| `fibo`, `hires` | Intermediate passes under `work/`. |
| `web` | The `web/<photo>` prefix for [Web Export](#web-export). |
| `photo_id` | The name alone, for example to use in a caption. |

### Reuse Restoration

Change the finish of a photo or a whole batch without running the restore model again. The node takes the place of the **Save Image** after VAE Decode. It saves each result, and the next time the result would come out the same, it loads that file. The restore model, its prompt writer and Claude don't run, even after a restart. [Example 07](examples.md#07-restore-a-shoebox-of-photos) uses it for Fibo.

| Input | What to connect |
| --- | --- |
| `restored` | The restore model's result, from VAE Decode. |
| `original` | The photo that goes into the restore model, such as the cropped scan. |
| `filename_prefix` | [Output Names](#output-names)' `fibo` output. |
| `known_facts` | In a batch, the loader's `notes`. |
| `reuse` | Turn off to run the restore model every time. |

A saved result counts only if all of this is the same as when it was made:

- the pixels of `original`, so another scan or crop needs a new restoration
- the known facts
- every setting of the nodes before this one, such as the model names, the prompt writer's instructions and the seed

Changes after this node don't matter. The report says which file it reused or saved. Results saved by other nodes, or by Example 07 before it had this node, aren't reused, because they don't carry this information. It's stored in the PNG, so a copy that lost its metadata isn't reused either.

The node compares file names, not the files behind them. If you replace a model or a second reference image with another file of the same name, turn `reuse` off for one run.

Connect `is_new` to [Run If](#run-if) for extras that should run only with the restore model, such as a preview of the prompt. The `image` output is the saved 8-bit picture on every run, so a reused result is identical to a new one.

### QA Gate

Pause to review an image and optional text. Connect `original` for a before-and-after slider and face scores. Click a score to inspect the face without boxes, then **Full photo** to return. Double-click the preview to open the restored image in a new tab at up to 2560 pixels on the long side.

When a run stops at a gate whose banner you can't read on screen, a notification names the gate: the banner is out of view, the canvas is zoomed out below 60% (as when a long workflow is fitted to the window), or the gate is collapsed. **Go to gate** expands the gate, brings it into view and zooms in far enough to read it. A run that stops while another workflow tab is open is announced when you come back to its tab. There's no notification while more runs from the same workflow are queued, such as the rest of a batch.

| Control | What happens |
| --- | --- |
| **Approve & continue** | Replays the workflow so the nodes after the gate run. While the replay runs, the panel stays on this take even if other batch photos finish. Upstream work comes from the cache where ComfyUI can reuse it. Changing the reviewed image or text requires fresh approval. Regenerating instead of using a cached result can change even one 8-bit RGB value and prompt another check. If that happens, review the new result before approving again. If caching is disabled and every run produces different pixels, save the take and approve the saved image in [Example 10](examples.md#10-approve-held-photos-from-a-batch). |
| **New seed & run** | Changes the seed selected under **New seed on** and runs again. In a batch, the new seed is for this photo only, and the seed on the node stays the same for the others. Both are hidden when nothing upstream has a seed to change, such as a gate fed by a loaded photo. |
| **Load image…** | Uses an image from disk without rerunning upstream image generation. In a batch, run once first so the gate knows which photo the replacement belongs to. |

Each button queues one run for the photo the gate shows, whatever the batch count in the **Run** menu. In the [review queue](#review-a-batch), a successful save also opens the next photo.

The workflow saves your **New seed on** selection. **Auto** picks the nearest upstream seed on the image branch, usually the sampler. Pick a specific node to change only its seed, such as the prompt writer's. **Everything upstream** changes all available upstream seeds for a new prompt and image. It appears when more than one seed is available.

#### Inspect reconstructed faces

Connect [Color Only](#color-only)'s `details` to QA Gate's `color_only` input and turn on `remove_damage` in Color Only. Keep the same crop between the two nodes. If you switch between Color Only and another image, switch the details with it. Examples 06, 07, 09 and 11 already do this. Reopen the templates or add the connection to a saved workflow.

**Find the repair.** In [Example 06](examples.md#06-restore-a-damaged-family-photo), look for **6 R** on the woman seated in front. The dashed purple outline means Color Only used the restoration for her entire face. The red score of `0.33` shows low resemblance to the scan. A reconstructed face can also score green or be too small to score.

<p align="center">
  <a href="images/qa_gate_reconstructed.webp"><img src="images/qa_gate_reconstructed.webp" width="534" alt="Wallin family portrait in QA Gate with five green face scores. Face 6 has a dashed purple outline around its red score box and a Reconstructed button below the photo."></a>
</p>

**Compare the face.** Click the dashed box or its **Reconstructed** button. Drag the divider or use the arrow keys to see how much of the face survives in the scan. Choose **Full photo** to return to the group.

<p align="center">
  <a href="images/qa_gate_reconstructed_detail.webp"><img src="images/qa_gate_reconstructed_detail.webp" width="534" alt="Face 6 selected in QA Gate. The left half shows where the print flaked away across the eye and cheek. The right half shows Fibo's reconstruction."></a><br>
  <em>On the left, flaking obscures the eye and cheek. On the right, Fibo filled them in. The surviving print can't tell us exactly how those features looked.</em>
</p>

When QA Gate holds a take, it adds the reasons, any connected Color Only record and a fingerprint of the `original` pixels to ComfyUI's shared PNG metadata. **Save Image** includes them unless metadata is disabled. [Example 10](examples.md#10-approve-held-photos-from-a-batch) checks that the record belongs to the held pixels, then looks for the matching `_1_before` PNG in that photo's folder. **Load image…** clears the markers for the replacement.

#### Review a batch

Open [Example 10](examples.md#10-approve-held-photos-from-a-batch) or set up [Load Photo From Folder](#load-photo-from-folder) with `only` set to `review queue`. Use the same input and output folders as the original batch. Leave the index control on `fixed`. The queue chooses the photo, and **Queue folder** is hidden.

| From the loader | To QA Gate |
| --- | --- |
| `held_take` | `image` |
| `review_original` through the switch below | `original` |
| `held_color_only` | `color_only` |
| `review` | `review` |

**Reuse the batch crop.** In the original batch, send the same corrected scan to QA Gate's `original` and **Save Image** with [Output Names](#output-names)' `before` prefix. In the review workflow, connect `has_saved_crop` to an **If/Else Switch**, `review_original` to `on_true` and the input scan through **Perspective Correct** to `on_false`. Feed the switch output to both QA Gate's `original` and Web Export's `before`. Perspective Correct runs only when the loader can't verify a saved crop. In that case, check the alignment before approving.

Connect QA Gate's approved `image` to **Save Image** with [Output Names](#output-names)' `after` prefix. The queue counts only readable `_2_after` images as finished. If you also use Web Export, pass the approved image through **Run If** with Web Export’s `exported` output connected to `condition`. This keeps the photo in the queue if export fails. Set the batch count to `1` and press **Run**.

**Reviewing 2 of 7** means this is the second filename among the seven photos with a saved review take. Each keeps its number as you approve or skip photos. The remaining count includes the current photo. The original hold reason comes from the saved PNG and can differ from the fresh scores. When the reason is unavailable, QA Gate says so.

- **Approve & continue** saves the displayed take. **Load image…** saves a replacement for this photo only. The queue always asks for a decision, even if the new scores meet `auto_approve_faces`. Keep the workflow open to advance automatically after saving.
- **Mark for retake** turns this take down and opens the next photo. The next time you press **Queue folder** on the batch's loader, set to `not finished`, it restores the photo again with a new seed. It changes the seed that **New seed on** selects in the batch's own QA Gate, for that photo only. Later **Queue folder** runs give the photo the same seed again, unless you change the seed on the node. If you use **Run** instead, change the seed yourself, or you get the same result. The new take is approved or held like any other, and the old one stays on disk.
- **Keep finished photo** replaces **Skip for now** when the photo is already finished and this is a newer take of it. It leaves the finished photo as it is, and the queue won't offer that take again. Approving the take instead saves it as the next `_2_after` and replaces the web files.
- **Skip for now** moves this take behind the others without saving an approval. Skipping the last remaining photo pauses review. The loader stores the skip order and the takes you turned down in a small `.photo-finish-review-*.json` file in the batch output folder. Removing it puts those takes back in the queue and leaves approvals intact.
- **Run** resumes from disk after a pause or restart. If the take changes while you're looking at it, the gate asks you to review the new one.

If a scan or its newest held take is unreadable, the queue names the damaged file and moves on. It leaves that photo pending, even if an older take opens. When only damaged files remain, QA Gate says **Review paused**. Repair the files and press **Run** to try again. If the scan is intact, you can also resume [Example 07](examples.md#07-restore-a-shoebox-of-photos) to save a new numbered take alongside the damaged one.

When two gates hold identical pixels in the same run, Save Image shares their PNG metadata. QA Gate leaves out conflicting details so another photo’s repair markers or crop cannot appear on this one.

#### Automatic batch review

Connect `original` and set `auto_approve_faces` to a minimum score. The default `0` always asks. [Example 07](examples.md#07-restore-a-shoebox-of-photos) uses `0.80`.

- By default the gate approves when at least one face can be judged, all faces meet the threshold and none is missing, added or too small.
- Turn on `hold_reconstructed_faces` to require manual review of any whole-face repair, even above the threshold. With this option on, automatic approval requires an explicit zero from Color Only. Missing details or disabled `remove_damage` also stop the run for review. **Approve & continue** still works.
- Otherwise `held` is true, including when no faces are detected. If a score falls short, the report identifies the lowest-scoring face and shows the score it needed. Connect `held` to [Run If](#run-if)'s `condition` and route `take` through `value` to save a review copy.
- `ok_above` and `check_above` set the green, yellow and red boundaries at `0.80` and `0.65` by default. Match them to [Face Identity Check](#face-identity-check) if you change its settings. These colors are independent of automatic approval.

<details>
<summary>See QA Gate with manual review of reconstructed faces enabled</summary>

<p align="center">
  <a href="images/node_qa_gate.webp"><img src="images/node_qa_gate.webp" width="508" alt="QA Gate with color_only connected and advanced inputs expanded. The auto_approve_faces threshold is 0.80 and hold_reconstructed_faces is on."></a><br>
  <em>With these settings, automatic approval requires every face to score at least 0.80 and Color Only to report zero reconstructed faces. The hold is off by default.</em>
</p>

</details>

<details>
<summary>How long a loaded replacement stays active</summary>

When `original` changes each run with Load Photo From Folder, a replacement applies to that photo only. On the next photo the gate sets it aside, tells you and checks the incoming take. Outside a batch the replacement stays active until cleared.

A loaded image saved in a workflow before 0.4.0 also stays active. Clear it and load it again before running a batch. See [example 10](examples.md#10-approve-held-photos-from-a-batch).

</details>

<details>
<summary>Fields in the qa JSON output</summary>

The gate emits `qa` even when a photo is held. You can save it with the held take or connect it to [Web Export](#web-export)'s `details` to include it in the manifest. The record excludes image data and paths. A loaded image appears by filename only.

| Field | Meaning |
| --- | --- |
| `state` | `approved` by hand, `auto` by threshold, `override` for a loaded image or `held` for review. |
| `auto_approve_faces`, `ok_above`, `check_above`, `min_face` | Approval, display and size thresholds for this run. |
| `faces` | Each face's `score` (three decimals, with extra precision near thresholds), `verdict` and `box` as fractions of width and height. A missing or added face has a `null` score. When locations are available, `reconstructed` says whether the face matched a whole-face repair. |
| `hold_reconstructed_faces` | Present and `true` when manual review of reconstructed faces is enabled. |
| `lowest` | Lowest score, `0` for a missing or added face, or `null` when none was judged. |
| `held_because` | Reasons for holding a photo. Empty after approval or when `auto_approve_faces` is `0`. |

</details>

### QA Video Gate

The gate checks every frame at 8-bit RGB precision, the frame rate and the audio samples. Re-encoding can require a new approval.

Connect the draft clip to `video` to review motion with audio. Use the same approval and reseed controls as [QA Gate](#qa-gate) before starting a slower upscale. [Example 05](examples.md#05-approve-animate-and-publish-a-restored-photo) shows both review stages.

### Web Export

Connect the cropped scan to `before`, the finished photo to `after` and [Output Names](#output-names)' `web` output to `prefix`. The last path segment of `prefix` becomes `<name>`. The `manifest` output gives the path to the JSON file. The `exported` output becomes true once Web Export has written all the files, including the manifest.

Use the manifest to select files for publication. When you change formats or disconnect the video, files from earlier exports with different names stay on disk.

Web Export builds the new files in a temporary folder before replacing the previous export. It installs the manifest last. If replacement fails, it restores the previous files. If the system prevents recovery, the error gives the backup folder to check. Leave room for the new files while exporting, especially for video.

| File | Contents |
| --- | --- |
| `<name>_before.<ext>`, `<name>_after.<ext>` | Stills with identical pixel dimensions in AVIF, WebP, or JPEG. |
| `<name>.json` | Manifest listing the exported files, caption, and dimensions, with `schema` (its format version, now `1`). It adds QA Gate's `qa` record when `details` is connected and Color Only's `color_only` record when `color_only` is connected. |
| `<name>_video.mp4` | Fast-start H.264 video (written when `video` is connected). |
| `<name>_poster.<ext>` | First video frame (written when `video` is connected). |

| Input | Default | What to adjust |
| --- | --- | --- |
| `long_side` | `2048` | Set the stills' long side in pixels, capped at the finished image's size. |
| `image_format` | `avif` | Choose `avif`, `webp` or `jpeg` for stills and the poster. |
| `quality` | `80` | Raise for higher still image quality. |
| `video_long_side` | `1920` | Downsize larger clips to this long side. Zero keeps the original size. For unscaled clips, the encoder repeats the last row or column when H.264 needs even dimensions. Audio at sample rates unsupported by AAC is converted to 48 kHz. |
| `video_crf` | `24` | Lower for higher video quality and larger files. |

Connect QA Gate's `qa` output to `details` to include the approval record. Web Export accepts a JSON object with `state` set to `approved`, `auto`, `override` or `held` and keeps only QA Gate's top-level fields. It omits invalid input, such as text passed through a bypassed gate, and explains why in the report.

Connect [Color Only](#color-only)'s `details` output to `color_only` to record how much of the photo came from the restoration and which faces it rebuilt. Web Export keeps only the fields below. It omits invalid records and ignores the upstream record when QA Gate passes on a replacement from **Load image…** (state `override`).

| Field | Meaning |
| --- | --- |
| `color` | `colorized`, `none` (neutral black and white) or `print tone`, from Color Only's `color` input. |
| `damaged` | Share of the photo, from `0` to `1`, where the restoration's detail replaced the scan's: found damage and `repair_mask`, minus `protect_mask`. `null` when `remove_damage` is off and `repair_mask` isn't connected. |
| `faces_taken_whole` | How many faces were mostly lost to damage and taken whole from the restoration. `null` when `remove_damage` is off, because no face was checked. |
| `reconstructed_faces` | One `[left, top, right, bottom]` box per whole-face repair, as fractions of the result width and height. Includes unscored faces. Empty when none were reconstructed, `null` when detection was off and absent in older records. |
| `repair`, `protected` | Share of the photo that `repair_mask` and `protect_mask` cover, or `null` when not connected. |
| `padding` | `true` when the original had padded margins, which the restoration filled. |
| `fit`, `match` | How the restoration's frame was found in the scan (`stretch`, `cover crop` or `center crop`), and how well it lines up. Below `0.2` it barely does. |

When a switch picks Color Only or the restoration's own result, as in examples 06, 07, 09 and 11, pass `details` through a second switch on the same boolean. The manifest then describes Color Only only when its result is the one exported.

<details>
<summary>Example manifest for a portrait approved by hand after one low face score</summary>

The face list is shortened to two entries. `held_because` is empty because the photo has now been approved. The face that scored low is the one Color Only took whole from Fibo, since flaking had destroyed most of it.

```json
{
  "schema": 1,
  "id": "wallin-family-1907",
  "caption": "",
  "width": 1480,
  "height": 2048,
  "before": "wallin-family-1907_before.webp",
  "after": "wallin-family-1907_after.webp",
  "video": null,
  "qa": {
    "state": "approved",
    "auto_approve_faces": 0.8,
    "ok_above": 0.8,
    "check_above": 0.65,
    "lowest": 0.531,
    "faces": [
      {"score": 0.962, "verdict": "same person", "reconstructed": false, "box": [0.196, 0.304, 0.28, 0.384]},
      {"score": 0.531, "verdict": "likely changed", "reconstructed": true, "box": [0.45, 0.385, 0.536, 0.467]}
    ],
    "faces_too_small": 0,
    "min_face": 96,
    "held_because": [],
    "override": null
  },
  "color_only": {
    "color": "colorized",
    "damaged": 0.318,
    "faces_taken_whole": 1,
    "reconstructed_faces": [[0.449525, 0.384756, 0.535984, 0.466599]],
    "repair": null,
    "protected": null,
    "padding": false,
    "fit": "stretch",
    "match": 0.861
  },
  "created": "2026-12-15T16:40:00+00:00"
}
```

</details>

### Run If

Connect the optional branch to `value`. With `condition` on, the value passes through unchanged. Turn it off to skip work needed only for this input and the downstream nodes, including file writers. Use it to toggle a high-resolution video pass or save only the photos held for review.

[Back to the node index](#node-index)&emsp;[Workflow gallery](examples.md#workflow-gallery)&emsp;[Photo Finish](../README.md)
