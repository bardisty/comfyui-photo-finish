# Node reference

[Back to README](../README.md)&emsp;[Examples guide](examples.md)

[Finishing](#finishing) (5)&emsp;[Restoration](#restoration) (6)&emsp;[Pipeline](#pipeline) (6)

Every node includes hover tooltips for its inputs and outputs inside ComfyUI.

## Finishing

Chain these five nodes in the order below, placing **Smart Grain** last after any resizing. Each node measures the incoming image, nudges it toward a target, and prints what it changed on the node.

![The five finishing nodes chained after Load Image, each showing its settings and the report from a run on a photo of a woman at a cafe](images/node_finishing.webp)

### Smart Color Balance

Neutralizes color casts by reading the tint of the most neutral pixels and applying white-balance gains in linear light. When even the most neutral pixels carry real color (such as grass and sky), it lowers confidence and reduces the correction.

For a faded color print or slide, set `mode` to `faded color print`. That moves each color channel's black and white endpoints toward the three channels' average before white balancing, which removes casts that differ between shadows and highlights. See [example 10](examples.md#10-restore-the-color-of-a-faded-color-photo).

### Smart Tone

Moves black and white points (the 0.5th and 99.5th percentiles of OKLab lightness) toward target levels with a smooth roll-off at both ends instead of hard clipping. Hue and chroma stay intact.

### Smart Saturation

Pulls overall colorfulness (90th-percentile OKLab chroma) toward a target so muted and oversaturated photos end up consistent. Cuts hit the most vivid colors hardest, boosts lift muted colors while protecting skin tones, and near-monochrome photos stay untouched. Connect an optional `reference` image to match the colorfulness of another finished photo across an album.

### Smart Halation

With `glow_color` set to `source color` (the default), cyan highlights cast cyan light, warm highlights cast warm light, and white highlights stay neutral. Colors mix where glows overlap. Choose `red-orange` to simulate traditional film halation. Only light spilling past highlight edges is added. Photos without bright highlights get no glow. Because the spread is measured as a percentage of the short side, the glow looks the same at any resolution.

### Smart Grain

Adds midtone-weighted film grain sized in millimeters for the chosen film format (`35mm`, `medium format (6x7)`, or `large format (4x5)`) and ISO (`100` to `1600`), so a preview and a high-res final match at print scale. It measures the fine noise already present in the flattest parts of the image and adds only the missing amount. Place it last, after any resizing.

## Restoration

### Perspective Correct

Flattens a print shot at an angle or crops a scan off its card mount using an interactive four-handle corner editor on the node. Connect it directly to `Load Image` to preview the photo and drag handles before running. With `aspect_ratio` on auto, it estimates the original print proportions from the perspective geometry and snaps to standard print ratios (`1:1`, `5:4`, `4:3`, `7:5`, `3.5x5`, `3:2`) when within 2.5%. Shown in [example 04](examples.md#04-straighten-a-phone-photo-of-a-framed-print).

`corners_mode` can find the corners for you, on each run and for each image of a batch:

- `manual` (the default) uses the handles.
- `auto: print` finds a print lying on a flat background, such as a flatbed scanner lid or a plain table. It reads the background color from the frame's border, outlines the region that differs from it, and fits the four sides to the print's edges at full resolution. Each side sits just inside the edge, so a slightly wavy edge doesn't leave a line of background along the crop. A print's own plain border counts as background when it's the color of the frame's edge, so a print scanned edge to edge with a white margin loses the margin; use `manual` to keep it. For flatbed scans, set `aspect_ratio` to `auto (average edge lengths)`, as example 07 does: a scan has no perspective, so recovering one turns a slight error in the found corners into a stretched print.
- `auto: photo inside mount` finds the card the same way, then searches again inside it, with the mount as the background, for the photo pasted on it. On a scan that's already cropped to the card, the whole frame counts as the card. If it finds the card but no clear photo on it, it uses the card's corners.

When it isn't sure, it uses the handles (the full frame if you never moved them), and the report says why, for example `auto: no flat background around the edges, used the saved corners`. That's on purpose: a wrong guess could crop into the photo. Expect a fallback for a scan already cropped to the photo's edges, a white print on a white lid, and a print running off the edge of the scan. Phone shots of a print on a wall or in a frame, such as example 04, stay manual: the frame and the room aren't a flat background.

In an auto mode the editor draws the found corners in orange, marked *detected*, after a run. They're never written into the handles, so the next photo of a batch can't inherit them and the saved workflow doesn't change from run to run. The handles stay editable as the fallback, and the straightened preview under the editor appears once a run has shown which corners it used. Images in one batch share one output size: a photo that comes out a few pixels off is resized to the first one's size, and the report says so, but a batch of differently shaped prints stops with an error rather than stretch them. Load those one at a time, as [Load Photo From Folder](#load-photo-from-folder) does.

Masks drawn on the photo, such as [Color Only](#color-only)'s `repair_mask` and `protect_mask` painted with the mask editor on Load Image, stop lining up once the photo is straightened. Connect them to the optional `mask` and `mask_2` inputs and take them from the `mask` and `mask_2` outputs instead: each comes out warped exactly like the image, with the same corners (found or fallback in an auto mode), the same output size and margin, and the same resize in a batch. One mask applies to every image of a batch; a batch of masks pairs with the batch of images. A mask drawn at another size is stretched to the image first, and the report says so. An output whose input isn't connected, or is empty (Load Image's placeholder when nothing is painted), is an empty mask the size of the image output.

### Describe Scene Colors

Asks a local vision model for the natural colors of the setting (such as blue sky, green lawn, or clear water) while leaving out people. A filter strips mentions of people, animals, clothing, painted surfaces, and vehicles, and a yes/no pass verifies sky, clouds, water, and snow before keeping them. It also spots flat padded borders from `Pad Image` and appends an outpainting instruction.

Append `scene_prompt` to your main prompt when using restoration models that take plain text. For Fibo 2, use [Fibo Edit Prompt](#fibo-edit-prompt), which runs the same checks internally.

### Fibo Edit Prompt

Writes a structured JSON (VGL) caption describing the finished photo and a short edit instruction for Fibo 2.

| Input | What it does |
| --- | --- |
| `provider` | Selects a local vision model loaded through **Load CLIP** or Claude via the Anthropic API. |
| `known_facts` | Overrides the model's guesses about people, objects, colors, or era. See [example 06](examples.md#06-restore-a-damaged-family-photo) for tips. |
| `instruction` | Tells Fibo what to change, such as what to continue beyond each edge of a padded scan. |
| `subject_detail` | Defaults to `auto`. Describes people closely in portraits and more generally in groups or distant scenes, where overly detailed descriptions can cause Fibo to invent extra people. |
| `verify` | Checks whether sky, clouds, water, or snow are actually present before adding them to the caption. |
| `detect_borders` | Detects flat padding around the photo and adds instructions to extend the scene into it. |
| `claude_megapixels` | Controls how much detail Claude sees (default `2 MP`, max ~`3.58 MP`). Larger images can improve the prompt but use more input tokens. |
| `output` | Setting `black and white` switches the caption to grayscale tones and asks Fibo to repair without colorizing. Only built-in instructions switch automatically; custom instructions stay as written. See [example 09](examples.md#09-restore-a-damaged-photo-without-colorizing-it). |

When `provider` is set to `claude`, the node sends a resized copy of your photo to the Anthropic API and may incur API charges (the default local vision model stays on your machine). It checks for an Anthropic API key in this order and uses the first one found:

1. `ComfyUI/user/anthropic_api_key.txt`
2. `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` in ComfyUI's environment (restart ComfyUI after setting an environment variable so it picks up the change)
3. An `ant auth login` profile

API keys are never saved into workflows or image metadata.

<details>
<summary>Node screenshot</summary>

<img src="images/node_fibo_edit_prompt.webp" width="468" alt="Fibo Edit Prompt node with image and clip inputs, the known_facts and instruction boxes, and its advanced settings shown">

</details>

### Fibo Fast Sampling

Place **Fibo Fast Sampling** between **Load Diffusion Model** and **KSampler**. On an RTX 5080, the default `balanced` preset cuts a 50-step, 3.4 MP render from about 6 minutes 15 seconds to 2 minutes 20 seconds with no visible quality loss on the test images.

| Preset | Approximate speedup | When to use it |
| --- | --- | --- |
| `balanced` (default) | 2.6× | Start here for most restorations. |
| `strict` | 2.0× | Stay closer to the stock 50-step result. |
| `fast` | 3.5× | Try variations quickly when sparse attention is available. |
| `off` | 1.0× | Pass the model through unchanged for a baseline comparison. |

During the smooth middle steps, the sampler forecasts flow velocity across noise levels and reuses the CFG guidance difference on alternating passes, then skips the negative pass during low-noise refinement. After the first 20% of steps, `fast` enables sparse attention while keeping the text's gist tokens dense to preserve colors.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/fibo_fast_benchmarks_dark.png">
  <source media="(prefers-color-scheme: light)" srcset="images/fibo_fast_benchmarks_light.png">
  <img width="960" alt="Fibo 2 on RTX 5080. Strict clears 45 dB on both photos at 1.98x and 1.97x speed. Balanced reaches 2.68x at 49.38 dB and 2.74x at 44.79 dB. Fast reaches 3.47x and 3.63x below 45 dB. Skipping 61 of 100 CFG passes saves work across all CUDA stages." src="images/fibo_fast_benchmarks_dark.png">
</picture>

### Color Only

Takes color and broad light and shade from a colorized or restored image and restores fine detail (facial features, hair, and texture) from the full-resolution scan.

- **Alignment.** Finds the restoration's frame in the scan automatically, even if it was downscaled, stretched, or center-cropped. Color is upsampled with guided filtering in OKLab so it doesn't bleed across edges.
- **Damage removal.** With `remove_damage` enabled, repaired regions where dust, scratches, cracks, or flaking were fixed come from the restoration instead of the scan. Inspect the `damage` mask output to verify what changed. Stricter thresholds around eyes protect catchlights; when most of a face is missing, the whole face comes from the repair.
- **Repair and protect masks.** Draw masks on the image connected to `original`, for example with the mask editor on Load Image, and connect them to `repair_mask` and `protect_mask`. `repair_mask` takes the restoration's detail where the detector missed damage, and also works with `remove_damage` off for purely manual repairs. `protect_mask` keeps the scan's detail where the detector flagged texture that should stay, such as lace or a faint face, and overrides both the detector and `repair_mask`. Protected areas count as intact when Color Only decides whether a face is mostly lost, so protecting a face stops it from being taken whole. Masks follow the same alignment as the scan and are feathered so their edges don't show. The `damage` output shows the combined mask that was used.
  A mask drawn on Load Image lines up only while the scan reaches `original` unchanged. If Perspective Correct straightens it, connect the mask through Perspective Correct's `mask` / `mask_2` too, and take it from the matching output. If Pad Image extends the scan, draw on Pad Image's output instead (save it and load the saved image). A mask whose size differs from `original` is stretched to fit, and the report says so.
- **Black-and-white repair.** Set `color` to `none (black and white)` to keep repairs and intact detail in neutral gray.
- **Outpainted margins.** When `original` is padded for outpainting (for example by Pad Image), the padded bands come from the restoration, and the scan's grain and paper texture fade out over `edge_transition` (an advanced input, percent of the short side, default 3) as they near each padded side. The new margins join the scan without a seam in its texture. Unpadded sides are untouched. With `remove_damage` on, a face near a padded side keeps the scan's detail up to the edge, and the report says so. To keep other detail that runs to the edge, such as a hand or lettering, draw over it in `protect_mask`. The `damage` output doesn't include the fade. Workflows saved in the UI before 0.4.0 load with the default 3; set it to 0 to keep their previous look. See [example 11](examples.md#11-extend-a-tightly-cropped-photo).
- **Keep the print's tone.** Set `color` to `print tone (from the original)` to keep a sepia or toned print's own tint in a black-and-white repair. Color Only measures the scan's tint at each lightness on intact paper, ignoring damage, `repair_mask`, and padded bands, then applies it by the result's lightness, so repairs and outpainted margins match their surroundings. The report gives the tint where it's strongest, for example `print tone: warm, a +0.005 b +0.036 in the midtones`, and calls it `split` when another range is tinted clearly differently, such as brown shadows under greenish whites. One curve covers the whole print, so a region toned differently from the rest, such as a yellowed inset, takes the print's main tint. A gray scan stays gray. Don't follow it with Smart Color Balance, which would remove the tint as a color cast, or Smart Saturation, which would push it toward its target colorfulness.

See [example 02](examples.md#02-restore-and-colorize-a-cabinet-card) and [example 08](examples.md#08-keep-the-original-faces-in-any-restoration).

### Face Identity Check

Compares matching faces in the original and restored photos using grayscale FaceNet embeddings so colorization alone doesn't count as a change. Returns `annotated`, `lowest_similarity`, and `report`, and flags missing or newly added faces (`lowest_similarity` returns `0` when a face is missing or added, and `1` when there is nothing to judge).

| Box color | Default similarity | Meaning |
| --- | --- | --- |
| Green | 0.80 or higher | Likely the same person. |
| Yellow | 0.65 to below 0.80 | Check the face against the scan. |
| Red | Below 0.65 | The face likely changed. |

Harmless differences like JPEG compression score `0.82` to `1.0`. Adjust `ok_above` and `check_above` to change the thresholds.

Face Identity Check and QA Gate use FaceNet (`InceptionResnetV1`) from [facenet-pytorch](https://github.com/timesler/facenet-pytorch) (MIT code). On the first face comparison, the weights (~110 MB) download automatically from the facenet-pytorch release, pass a SHA-256 checksum check, and cache to `models/facenet/` inside your ComfyUI models folder. Face detection uses kornia's lightweight YuNet detector, which downloads from GitHub on first use (also triggered by Fibo Edit Prompt with `subject_detail: auto` and Color Only with `remove_damage` enabled).

> [!WARNING]
> The FaceNet weights were trained on the VGGFace2 dataset, which is licensed for non-commercial research only. Check whether those terms fit your use case before using face scoring commercially.

## Pipeline

### Load Photo From Folder

Loads one photo per run from a folder in alphabetical order and increments `index` automatically after each run. Queue as many runs as you have photos to process a full directory. When a `.txt` file sits next to a photo with the same base name, its contents come out on `notes` so you can wire them into `known_facts`.

`only` filters the folder against what [Output Names](#output-names) has already saved in `output_folder` (set it to Output Names' `folder`, and connect `photo_name` and the image to Output Names so the names match: a file name with no letters or digits, such as `写真.jpg`, is named from the image):

| `only` | Loads |
| --- | --- |
| `every photo` | Every photo, as before. |
| `not finished` | Photos with no `<photo>_2_after` or `<photo>_2_review` yet, so a stopped batch resumes without sampling held photos again. |
| `held for review` | Photos with a `<photo>_2_review` and no `<photo>_2_after`. The newest held take comes out on `held_take` for QA Gate's `image`, so nothing is sampled again ([example 12](examples.md#12-approve-held-photos-from-a-batch)). |

`index` always counts every photo in the folder, so a run on a photo the filter excludes does nothing and the node's report says why (`photo 3 of 4: two_women_miaoli_1940s.jpg, already finished, skipped`). Queued runs never skip or repeat a photo as others finish. Two files whose names differ only in case or punctuation (`Family.jpg` and `family.png`) share one results folder; the report warns about it. QA Gate's **Approve & continue** and **New seed & run** replay the photo the panel shows, and `not finished` lets it through while ComfyUI still has that run cached: until another photo runs or ComfyUI restarts. After that the photo counts as saved, so approve it with `held for review`, or switch to `every photo` to retake it. If ComfyUI keeps the loader's earlier results (`--cache-lru`, or `--cache-ram` with a low inactive threshold), a batch resumed in the same session can run finished photos again: restart ComfyUI before resuming.

### Output Names

Generates consistent `filename_prefix` paths for save nodes so every output for a photo lands in `<folder>/<photo>/`. Final stages save at the top level, intermediate passes go into `work/`, web exports go into `web/`, and held batch results use the `<photo>_2_review` prefix.

<details>
<summary>Node screenshot</summary>

<img src="images/node_output_names.webp" width="428" alt="Output Names node with its ten filename outputs, photo_name and folder fields, and the folder it reported">

</details>

### QA Gate

Pauses execution until you review and approve the incoming image. The panel shows an interactive before-and-after slider (when `original` is connected), per-face similarity scores, and optional text. Click any face score to compare that face up close without boxes, click **Full photo** to return to the group, or double-click the preview to open the restored image in a new tab (up to 2560 px on the long side).

| Control | What it does |
| --- | --- |
| **Approve & continue** | Re-runs the workflow with upstream nodes cached so only downstream nodes run. Approval belongs to the exact image and text you reviewed, so a changed image or text pauses the gate again. |
| **New seed & run** | Changes the seed selected in **New seed on** and reruns the workflow. |
| **Load image...** | Replaces the current image with one from disk without rerunning upstream nodes. In a batch, where `original` changes by itself from run to run (Load Photo From Folder), the loaded image belongs to the photo it was loaded for: on the next photo the gate sets it aside, says so, and checks the incoming image. Run the workflow once before loading there, so the gate knows which photo the image replaces. Elsewhere a loaded image isn't tied to a photo, as before 0.4.0, and stays until you clear it. So does one loaded in a workflow saved before 0.4.0: clear it and load it again before running a batch. |

The workflow saves your **New seed on** choice, which controls which upstream seed changes when you click **New seed & run**:

- **Auto** picks the nearest upstream seed on the image branch, usually the sampler.
- **A specific node name** changes only that node's seed (for example, the prompt writer).
- **Everything upstream** changes all available upstream seeds for both a new prompt and a new image (shown when more than one seed is available).

For unattended batches, set `auto_approve_faces` to a minimum face score (`0` always asks; example 07 uses `0.80`; requires `original` connected). The gate approves automatically when at least one face is judged, every face scores at least that threshold, and none is missing, added, or too small to judge. Photos that don't pass (including photos with no detectable faces) come out with `held` set so [Run If](#run-if) can save them for review. Shown in [example 05](examples.md#05-approve-animate-and-publish-a-restored-photo) and [example 07](examples.md#07-restore-a-shoebox-of-photos).

The `qa` output describes how the image passed as JSON: `state` (`approved` by you, `auto`, `override` for a loaded image, or `held`), the thresholds, each face's `score` (3 decimals, `null` for a face missing or added), `verdict` and `box` (fractions of the image's width and height), `lowest` (the lowest score, `0` when a face is missing or added, or `null` when no face was judged), and `held_because`. It's sent while the gate holds too, so a batch can keep it with the held take. Connect it to Web Export's `details` to keep it in the manifest. No image data or paths: a loaded image is named by its file name only.

Face scores show green, yellow, and red at the same `0.80` and `0.65` thresholds as [Face Identity Check](#face-identity-check). If you changed them there, set `ok_above` and `check_above` in QA Gate's advanced settings to match. They change only the colors, not `auto_approve_faces`.

<details>
<summary>Node screenshot</summary>

<img src="images/node_qa_gate.webp" width="508" alt="QA Gate node before a run, with its inputs and outputs including qa, the empty review panel, the New seed on picker, and the auto_approve_faces, min_face, ok_above and check_above settings">

</details>

### QA Video Gate

Pauses execution for video clips with audio playback, using the same approval and reseed flow as [QA Gate](#qa-gate) so you can review a draft pass before running a slower upscale.

### Web Export

Writes web-ready files with consistent names on every run, using the last path segment of `prefix` as `<name>`.

| File | Contents |
| --- | --- |
| `<name>_before.<ext>`, `<name>_after.<ext>` | Stills with identical pixel dimensions in AVIF, WebP, or JPEG. |
| `<name>.json` | Manifest listing the exported files, caption, and dimensions, with `schema` (its format version, now `1`) and, when `details` is connected, QA Gate's `qa` record. |
| `<name>_video.mp4` | Fast-start H.264 video (written when `video` is connected). |
| `<name>_poster.<ext>` | First video frame (written when `video` is connected). |

Connect QA Gate's `qa` output to `details` to record how the photo was approved. Web Export takes a JSON object whose `state` is one of QA Gate's (`approved`, `auto`, `override`, `held`) and keeps only QA Gate's top-level fields from it. Anything else connected there, such as the text a bypassed QA Gate passes on in place of `qa`, is left out with a note in the report. For example, the manifest of a photo held back for one low face and then approved by hand, with its faces cut to two:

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
      {"score": 0.962, "verdict": "same person", "box": [0.196, 0.304, 0.28, 0.384]},
      {"score": 0.531, "verdict": "likely changed", "box": [0.45, 0.385, 0.536, 0.467]}
    ],
    "faces_too_small": 0,
    "min_face": 96,
    "held_because": [],
    "override": null
  },
  "created": "2026-12-15T16:40:00+00:00"
}
```

`held_because` lists why an auto-approving gate held the photo. It's empty once the photo is approved, and when `auto_approve_faces` is `0`, because then the gate always asks.

### Run If

Passes `value` through only when `condition` is enabled. When off, nothing upstream of `value` runs and downstream nodes (including save nodes) are skipped cleanly. Use it to toggle optional branches like a hi-res video pass or conditionally save held batch shots.
