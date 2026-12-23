<h1 id="top" align="center"><img src="docs/images/banner.png" alt="Photo Finish" width="100%"></h1>

<p align="center">
  <strong>Restore old photographs without losing the faces you recognize.</strong><br>
  <a href="#installation">Install</a>&emsp;
  <a href="#try-example-08">Try a portrait</a>&emsp;
  <a href="#examples">Example workflows</a>&emsp;
  <a href="#nodes">Node reference</a>&emsp;
  <a href="CHANGELOG.md">What's new</a>&emsp;
  <a href="CONTRIBUTING.md">Contribute</a>
</p>

AI restoration can repair a scratch and redraw someone's eyes in the same pass. **Photo Finish** for ComfyUI brings back fine details like eyelashes and strands of hair from the original scan. Use a restoration you already have or start with a single scan and restore it with Fibo 2.

<p align="center">
  <a href="#try-example-08"><img src="docs/images/color_only.jpg" width="760" alt="Close-ups of the mother and child in the original scan, Fibo 2 restoration and Color Only result"></a><br>
  <em>Compare the eyes and eyebrows across each row. Color Only combines the scan's detail with Fibo's color and repairs.</em>
</p>

**[Try Example 08](#try-example-08)** with the included scan and restoration. It needs only the small [face models](#face-model-downloads) and takes about 8 seconds on an RTX 5080 after the first download. You can also [try a faded slide](#try-a-faded-slide) without downloading any models.

## Installation

Photo Finish needs **ComfyUI 0.48.0 or newer** and **Python 3.10 or newer**.

Search for **Photo Finish** in **ComfyUI-Manager**, install it, then restart ComfyUI. Look for the nodes under **image → photo finish**.

**The examples run locally by default, with no API key.** Your photos stay on the machine running ComfyUI. [Web Export](docs/nodes.md#web-export) saves files there for you to share.

| What you want to try | Model downloads |
| --- | --- |
| [Correct a faded slide](#try-a-faded-slide), straighten a print, finish a generated image or [check a batch](docs/examples.md#07b-check-batch-status) | None for examples 01, 03, 04 and 07b |
| [Bring back facial detail](#try-example-08) in an existing restoration | YuNet and FaceNet (about 110 MB for FaceNet) on first use |
| [Repair or colorize a scan](docs/examples.md#ai-restoration-and-outpainting) | About 25 GB for Fibo 2 and the local Qwen prompt writer, plus the face models |
| [Animate a restored portrait](docs/examples.md#05-approve-animate-and-publish-a-restored-photo) | Face models, MiniMax H3 Pro and the H3 models |

**Using a CPU?** Start with 01, 03, 04, 07b or 08. The [compatibility tests](.github/comfyui-compat/compat.json) run those five workflows in CPU mode. The [timings below](#examples) are for an RTX 5080 with 16 GB of VRAM. GPU memory use depends on the workflow and image size.

**Claude is optional.** Choosing Claude for [edit prompts](docs/nodes.md#claude-api-key-setup) sends a resized photo and the prompt to Anthropic and may incur charges. [Compare local Qwen and Claude](#compare-qwen-and-claude) on the same scan.

<details>
<summary>Install manually with Git</summary>

From the folder containing `ComfyUI/`, run these commands with ComfyUI's Python environment active, then restart ComfyUI.

```sh
cd ComfyUI/custom_nodes
git clone https://github.com/bardisty/comfyui-photo-finish.git
cd comfyui-photo-finish
python -m pip install -r requirements.txt
```

The only extra Python dependency is `anthropic`, used when you choose Claude to write edit prompts.

</details>

<details>
<summary>ComfyUI-Manager blocked installation with <code>--listen</code>?</summary>

When ComfyUI listens on the network, Manager can block packs flagged by its security scan. Review the [security notes](SECURITY.md) first. If you trust the pack, add `photo-finish` on its own line in `ComfyUI/user/__manager/nodepack-whitelist.list`, next to `config.ini`.

</details>

### Try Example 08

1. In ComfyUI's template browser, look under `photo-finish` (`comfyui-photo-finish` for a manual clone). Open **08 Keep the original faces in any restoration**. You can also download the raw [workflow JSON](example_workflows/08_keep_the_original_faces_in_any_restoration.json) and drag it onto the canvas.
2. The workflow copies both sample images into `ComfyUI/input/` as it opens. Click **Run** with the defaults. White in the **Color Only** damage mask shows [where the restoration supplied the repairs](#what-color-only-preserves).
3. Compare the boy's eyes in the two **Face Identity Check** previews. In [the sample run](docs/examples.md#08-keep-the-original-faces-in-any-restoration), the redrawn face already scored `0.94`. Color Only brought back fine detail around his eyes and brows, and the score rose to `0.98`.

<p align="center">
  <a href="docs/examples.md#08-keep-the-original-faces-in-any-restoration"><img src="docs/images/any_restoration.jpg" width="760" alt="The boy's eyes in the scan, the restoration that scored 0.94 and the Color Only result that scored 0.98"></a><br>
  <em>Both scores are green. A high score means the faces look alike, even when the restoration has redrawn individual features.</em>
</p>

Find the result in `ComfyUI/output/photo_finish_examples/mother-and-children-1903-color-only/`.

**To use your own restoration**, load your scan and its restoration in the two **Load Image** nodes. In **Perspective Correct**, click **Reset** for a full scan or drag the corners to match the restoration's crop. The result is named after your scan.

### Try a faded slide

Open [Example 01](docs/examples.md#01-restore-the-color-of-a-faded-color-photo) in ComfyUI's template browser or drag the [workflow JSON](example_workflows/01_restore_the_color_of_a_faded_color_photo.json) onto the canvas. Click **Run**. In the [1974 slide](example_workflows/media/albuquerque_pennies_1974.jpg), the pavement should go from tan to gray and the mauve sky should turn bluer. Find the result in `ComfyUI/output/photo_finish_examples/albuquerque-pennies-1974/`.

> [!TIP]
> Click an empty spot on the canvas, then open the properties panel at the top right. Its **Parameters** tab lists the main controls. When you load your own photo, the result is named after its file, and a message offers to clear anything that still describes the sample, such as **Known facts** and the web caption.
>
> For the comparison slider, enable **Settings → Comfy → Nodes 2.0 → Modern Node Design**. On the classic canvas, use the **Save Image** preview.

## Examples

| I want to… | Start with | Time on an RTX 5080 |
| --- | --- | ---: |
| Bring back detail in a restoration I already have | [08 Original faces](docs/examples.md#08-keep-the-original-faces-in-any-restoration) | ~8 s |
| Fix a color cast or straighten a print | [01 Faded slide](docs/examples.md#01-restore-the-color-of-a-faded-color-photo) or [04 Framed print](docs/examples.md#04-straighten-a-phone-photo-of-a-framed-print) | Seconds |
| Add film grain and highlight glow to an AI image | [03 Generated image](docs/examples.md#03-finish-a-generated-image) | Seconds |
| Restore a scan in color | [02 Cabinet card](docs/examples.md#02-restore-and-colorize-a-cabinet-card) or [06 Damaged portrait](docs/examples.md#06-restore-a-damaged-family-photo) | ~3 min |
| Repair a print in grayscale or keep its sepia tone | [09 Black and white](docs/examples.md#09-restore-a-damaged-photo-without-colorizing-it) | ~3 min |
| Extend the edges of a cropped photo | [11 Outpainting](docs/examples.md#11-extend-a-tightly-cropped-photo) | ~3 min |
| Restore a folder of scans, then review flagged photos | [07 Batch](docs/examples.md#07-restore-a-shoebox-of-photos) → [10 Review](docs/examples.md#10-approve-held-photos-from-a-batch) | ~3 min/photo, then seconds per review |
| Check a batch for unfinished photos and missing exports | [07b Batch status](docs/examples.md#07b-check-batch-status) | Depends on folder size |
| Animate a restored portrait with sound | [05 Photo to video](docs/examples.md#05-approve-animate-and-publish-a-restored-photo) | ~9 min |

Select a thumbnail for the walkthrough or **JSON** for the workflow. Each example copies its [sample photos](example_workflows/media/) into `ComfyUI/input/` when it opens. Check the **Start here** group for model links and setup instructions.

### Work without downloading models

<table>
  <tr>
    <td align="center" width="25%">
      <a href="docs/examples.md#01-restore-the-color-of-a-faded-color-photo"><img src="docs/images/gallery/01.jpg" alt="Faded slide and corrected colors"><br><strong>01. Recover faded colors</strong></a><br>
      <a href="example_workflows/01_restore_the_color_of_a_faded_color_photo.json">JSON</a>
    </td>
    <td align="center" width="25%">
      <a href="docs/examples.md#04-straighten-a-phone-photo-of-a-framed-print"><img src="docs/images/gallery/04.jpg" alt="Angled phone photo and straightened pilot portrait"><br><strong>04. Straighten a framed print</strong></a><br>
      <a href="example_workflows/04_straighten_a_phone_photo_of_a_framed_print.json">JSON</a>
    </td>
    <td align="center" width="25%">
      <a href="docs/examples.md#03-finish-a-generated-image"><img src="docs/images/gallery/03.jpg" alt="Café portrait before and after adding 35mm grain"><br><strong>03. Finish an AI image</strong></a><br>
      <a href="example_workflows/03_finish_a_generated_image.json">JSON</a>
    </td>
    <td align="center" width="25%">
      <a href="docs/examples.md#07b-check-batch-status"><img src="example_workflows/07b_check_batch_status.jpg" alt="Four sample scans with three finished and one awaiting review"><br><strong>07b. Check batch status</strong></a><br>
      <a href="example_workflows/07b_check_batch_status.json">JSON</a>
    </td>
  </tr>
</table>

### Restore a scan with Fibo 2

<table>
  <tr>
    <td align="center" width="25%">
      <a href="docs/examples.md#02-restore-and-colorize-a-cabinet-card"><img src="docs/images/gallery/02.jpg" alt="Sepia cabinet card and colorized portrait"><br><strong>02. Colorize a portrait</strong></a><br>
      <a href="example_workflows/02_restore_and_colorize_a_cabinet_card.json">JSON</a>
    </td>
    <td align="center" width="25%">
      <a href="docs/examples.md#06-restore-a-damaged-family-photo"><img src="docs/images/gallery/06.jpg" alt="Flaked portrait and repaired face in color"><br><strong>06. Repair a family photo</strong></a><br>
      <a href="example_workflows/06_restore_a_damaged_family_photo.json">JSON</a>
    </td>
    <td align="center" width="25%">
      <a href="docs/examples.md#09-restore-a-damaged-photo-without-colorizing-it"><img src="docs/images/gallery/09.jpg" alt="Flaking repaired while preserving grayscale tones"><br><strong>09. Repair in black and white</strong></a><br>
      <a href="example_workflows/09_restore_a_damaged_photo_without_colorizing_it.json">JSON</a>
    </td>
    <td align="center" width="25%">
      <a href="docs/examples.md#11-extend-a-tightly-cropped-photo"><img src="docs/images/gallery/11.jpg" alt="Padded portrait and extended backdrop"><br><strong>11. Extend a cropped photo</strong></a><br>
      <a href="example_workflows/11_extend_a_tightly_cropped_photo.json">JSON</a>
    </td>
  </tr>
</table>

### Check faces, process batches and animate portraits

<table>
  <tr>
    <td align="center" width="25%">
      <a href="docs/examples.md#08-keep-the-original-faces-in-any-restoration"><img src="docs/images/gallery/08.jpg" alt="A child's eye in the scan, the AI restoration and the Color Only result"><br><strong>08. Preserve original faces</strong></a><br>
      <a href="example_workflows/08_keep_the_original_faces_in_any_restoration.json">JSON</a>
    </td>
    <td align="center" width="25%">
      <a href="docs/examples.md#07-restore-a-shoebox-of-photos"><img src="docs/images/gallery/07.jpg" alt="Two scans and their batch restorations"><br><strong>07. Restore a shoebox of photos</strong></a><br>
      <a href="example_workflows/07_restore_a_shoebox_of_photos.json">JSON</a>
    </td>
    <td align="center" width="25%">
      <a href="docs/examples.md#10-approve-held-photos-from-a-batch"><img src="docs/images/gallery/10.jpg" alt="Family scan and restoration held for review"><br><strong>10. Review a photo batch</strong></a><br>
      <a href="example_workflows/10_approve_held_photos_from_a_batch.json">JSON</a>
    </td>
    <td align="center" width="25%">
      <a href="docs/examples.md#05-approve-animate-and-publish-a-restored-photo"><img src="docs/images/gallery/05.jpg" alt="Restored family portrait and a frame from the animation"><br><strong>05. Animate a restored photo</strong></a><br>
      <a href="example_workflows/05_approve_animate_and_publish.json">JSON</a>
    </td>
  </tr>
</table>

<details>
<summary>Which models and node packs do I need?</summary>

**Face models only.** Example 08 includes both the scan and the restoration. Example 10 pairs each held photo with the matching crop saved by 07. Compare the faces, approve a take or skip it for later without running Fibo again.

**Restoration.** Examples 02, 06, 07, 09 and 11 use the face models and Fibo 2. ComfyUI's missing-models dialog links to [Fibo 2 Dev, its text encoder and VAE](https://huggingface.co/Comfy-Org/Fibo-2.0) and [Qwen3.5 9B](https://huggingface.co/Comfy-Org/MOSS-Image), which writes the edit prompt locally.

For a smaller, faster render, lower **Fibo's max megapixels** from `3.3` to `2`. With **Use Color Only** on, the finished photo keeps the resolution of the cropped scan.

**Animation.** Example 05 includes the scan and the restored portrait. It needs the face models, [MiniMax H3 Pro](https://github.com/bardisty/comfyui-minimax-h3-pro) v0.9.0 or later and the H3 models linked in the workflow.

**Optional Claude prompts.** [Set up an API key](docs/nodes.md#claude-api-key-setup) and set `provider` to `claude` in **Fibo Edit Prompt**. This also bypasses the **Vision model** loader, so ComfyUI doesn't ask for the 7.3 GB Qwen3.5 9B download.

</details>

<details>
<summary>Where the sample photos go</summary>

The pack ships its sample photos in [example_workflows/media/](example_workflows/media/). If a sample link in an older **Start here** note no longer opens, you can find the same photo there.

Opening an example copies the ones it uses into `ComfyUI/input/`, and examples 07, 07b and 10 copy the four scans in `example_workflows/media/shoebox/` and their text files into `ComfyUI/input/photo_finish_examples/shoebox/`. A file that's already there is left as it is.

To place the photos without opening the examples, copy them from the pack's folder in `ComfyUI/custom_nodes/`. The files at the top of `example_workflows/media/`, plus `shoebox/wallin_family_1907.jpg` for examples 06 and 09, go into `ComfyUI/input/`, and the contents of `example_workflows/media/shoebox/` go into `ComfyUI/input/photo_finish_examples/shoebox/`.

</details>

<details>
<summary id="face-model-downloads">Face model downloads</summary>

**Face detection** downloads YuNet from GitHub on first use. This includes **Color Only** with `remove_damage` enabled and **Fibo Edit Prompt** with `subject_detail` set to `auto`.

**Face scoring** in **Face Identity Check** and **QA Gate** also downloads FaceNet (~110 MB), verifies its SHA-256 checksum and caches it in `models/facenet/`. See [weight details](docs/nodes.md#face-identity-check).

**License warning.** The FaceNet weights were trained on the VGGFace2 dataset, which is licensed for non-commercial research only. Check whether those terms fit your use case before using face scoring commercially.

</details>

## What Color Only preserves

Connect the full-resolution scan to `original` and the restoration to `colorized`. [Color Only](docs/nodes.md#color-only) takes broad shading and color from the restoration. Fine detail such as eyelashes, hair and fabric texture comes from the scan. If the restoration changed the shape of a face, try another restoration first.

<p align="center">
  <a href="docs/examples.md#02-restore-and-colorize-a-cabinet-card"><img src="docs/images/example_card.webp" width="39%" alt="A 1903 cabinet card of a mother and two children before and after colorization"></a>
  <a href="docs/examples.md#06-restore-a-damaged-family-photo"><img src="docs/images/hero.webp" width="40.4%" alt="The 1907 Wallin family portrait before and after repairing the flaked print and adding color"></a><br>
  <em><a href="docs/examples.md#02-restore-and-colorize-a-cabinet-card">1903 cabinet card</a> and <a href="docs/examples.md#06-restore-a-damaged-family-photo">1907 Wallin family portrait</a>, restored with Fibo 2 using prompts written by Claude.</em>
</p>

With `remove_damage` on, Color Only uses the restoration's detail where it detects damage. In the Wallin portrait, look at the father's forehead. The red overlay marks where Fibo filled gaps in the print.

![The father's face in the scan, the repair mask in red, Fibo's redraw and the final blend with the scan's surviving detail](docs/images/family_damage.jpg)

**What if most of a face is missing?** Flaking erased much of the seated young woman's face. Color Only used Fibo's reconstruction for her entire face. In [QA Gate](docs/nodes.md#inspect-reconstructed-faces), the dashed purple box and **R** mark that repair. The score measures resemblance to the scan. It can't establish what a missing feature looked like.

<p align="center">
  <a href="docs/nodes.md#inspect-reconstructed-faces"><img src="docs/images/qa_gate_reconstructed.webp" width="534" alt="QA Gate shows six faces in the Wallin portrait. A dashed purple box marks the woman seated in front, and her button reads 6: 0.33 Reconstructed."></a><br>
  <em>Face 6 scored 0.33 in this run. In QA Gate, click the dashed box or <strong>Reconstructed</strong> button to <a href="docs/nodes.md#inspect-reconstructed-faces">compare her face with the scan</a>.</em>
</p>

For batches, turn on [`hold_reconstructed_faces`](docs/nodes.md#automatic-batch-review) to review whole-face repairs even when every score is green. If a scratch remains or a repair covers detail you want to keep, [paint a repair or protection mask](docs/examples.md#06-restore-a-damaged-family-photo).

### Compare Qwen and Claude

Qwen and Claude each wrote a prompt for the [Wallin scan](example_workflows/media/shoebox/wallin_family_1907.jpg). Both Fibo 2 runs used the same crop, known facts, seed (`19071907`) and 50 sampling steps. These are Fibo's outputs **before** Color Only and the finishing nodes.

| Local Qwen3.5 9B (default) | Claude (optional, paid) |
| :---: | :---: |
| [![Fibo restoration with a Qwen prompt, showing a tan backdrop and purple dress](docs/images/wallin_fibo_qwen.webp)](docs/images/wallin_fibo_qwen.webp) | [![Fibo restoration with a Claude prompt, showing a blue backdrop and burgundy dress](docs/images/wallin_fibo_claude.webp)](docs/images/wallin_fibo_claude.webp) |

Compare the studio backdrop and the dress on the left. The scan alone can't tell you which colors are right. If you know a garment's color, enter it in **Known facts** before running [Example 06](docs/examples.md#06-restore-a-damaged-family-photo).

## Nodes

Select a node below for settings and examples in the [node reference](docs/nodes.md). In ComfyUI, hover over an input or output for its tooltip.

### Finishing

Use the five **Smart** nodes to correct faded colors or give a smooth AI render the texture of 35mm film. Each measures the image first, so a scan that already has enough grain gets no extra grain.

Chain the nodes you need in the order below. Put **Smart Grain** last, after resizing.

![Five finishing nodes connected after Load Image, with settings and measurement reports](docs/images/node_finishing.webp)

| Node | What it does |
| --- | --- |
| [Smart Color Balance](docs/nodes.md#smart-color-balance) | Neutralizes color casts and corrects uneven dye fade in prints and slides. |
| [Smart Tone](docs/nodes.md#smart-tone) | Adjusts black and white points with a smooth roll-off to preserve shadow and highlight detail. |
| [Smart Saturation](docs/nodes.md#smart-saturation) | Matches a target or reference photo's colorfulness while protecting skin tones. |
| [Smart Halation](docs/nodes.md#smart-halation) | Spreads each highlight's own color beyond its edges, with an optional red-orange film tint. |
| [Smart Grain](docs/nodes.md#smart-grain) | Measures existing texture and adds only the grain needed for the chosen film format and ISO. |

<p align="center">
  <a href="docs/examples.md#03-finish-a-generated-image"><img src="docs/images/generated_crop.jpg" width="680" alt="Close-up of a generated café scene before and after adding contrast, halation and 35mm grain"></a><br>
  <em>Example 03 skips Smart Color Balance to keep the warm light of dusk.</em>
</p>

### Restoration

| Node | What it does |
| --- | --- |
| [Perspective Correct](docs/nodes.md#perspective-correct) | Straightens photos and masks with four handles, or finds and crops prints on a flatbed scan or mount. |
| [Describe Scene Colors](docs/nodes.md#describe-scene-colors) | Describes likely scene colors for restoration models that accept plain text. |
| [Fibo Edit Prompt](docs/nodes.md#fibo-edit-prompt) | Writes a structured JSON caption and edit instruction with a local vision model or Claude. |
| [Fibo Fast Sampling](docs/nodes.md#fibo-fast-sampling) | Speeds up Fibo 2 sampling by about 2.6× in the 50-step RTX 5080 benchmark on `balanced`. |
| [Color Only](docs/nodes.md#color-only) | Combines a restoration's color and shading with original detail. Use masks to choose what to repair or protect. |
| [Face Identity Check](docs/nodes.md#face-identity-check) | Compares faces in grayscale and flags changed, missing or added faces. |

### Pipeline

<p align="center">
  <a href="docs/examples.md#07-restore-a-shoebox-of-photos"><img src="docs/images/shoebox.jpg" width="760" alt="Four scans above their restorations. Three passed automatically and one was held for review after a face scored 0.53."></a><br>
  <em>In <a href="docs/examples.md#07-restore-a-shoebox-of-photos">example 07</a>, QA Gate saved three portraits and held the fourth. <a href="docs/examples.md#10-approve-held-photos-from-a-batch">Example 10</a> goes straight to the held portrait and shows why it stopped.</em>
</p>

| Node | What it does |
| --- | --- |
| [Load Photo From Folder](docs/nodes.md#load-photo-from-folder) | Loads one photo and its matching `.txt` notes per run. **Queue folder** lines up every photo that still needs one. |
| [Batch Status](docs/nodes.md#batch-status) | Checks a folder without running models. Find unfinished photos, held takes, source mismatches and missing web exports. |
| [Output Names](docs/nodes.md#output-names) | Keeps each photo's intermediate files, review copies and final exports together with consistent filenames. |
| [Reuse Restoration](docs/nodes.md#reuse-restoration) | Saves the restore model's result and uses it again when only the finish changed, so a batch gets a new finish in seconds per photo. |
| [QA Gate](docs/nodes.md#qa-gate) | Pauses for a before-and-after comparison or auto-approves by face score. Records how each photo was approved. |
| [QA Video Gate](docs/nodes.md#qa-video-gate) | Lets you watch a clip with audio and request another take before upscaling. |
| [Web Export](docs/nodes.md#web-export) | Writes matched before-and-after stills, a JSON manifest with review and repair details, and optional H.264 video and poster. |
| [Run If](docs/nodes.md#run-if) | Skips an optional branch, including upstream work needed only by that branch. |

## Photo credits

<details>
<summary>Sample image attributions (7 archival photographs)</summary>

- Cabinet card of a mother and two children: Koene & Co., Batavia, 28 September 1903, via the [Rijksmuseum](https://commons.wikimedia.org/wiki/File:Portret_van_vermoedelijk_een_moeder_met_haar_twee_kinderen,_RP-F-F18867.jpg).
- Wallin family portrait: Carl Jette, around 1907, via [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Sofia_Jansdotter_Wallin_family.jpg).
- Lu Yuye and her classmates: Peng Ruilin, Taiwan, 1931 to 1935, via [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Portrait_photo_of_Lu_Yuye_with_classmates.jpg).
- Two women in Miaoli: Zhang A-xiang, Taiwan, 1940 to 1945, via [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Women_in_dresses_in_By%C5%8Dritsu.jpg).
- Family with three children: J. C. Knowles Collection at the [State Archives of North Carolina](https://www.flickr.com/photos/north-carolina-state-archives/8720643985/), no known copyright restrictions.
- Francelia Billington, American film actress: 1917, J. Willis Sayre Collection of Theatrical Photographs, via [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Actress_Francelia_Billington_(SAYRE_7602).jpg).
- Child laying pennies on a railroad track in Albuquerque: Charles O'Rear for the EPA's DOCUMERICA project, June 1974, US National Archives, via [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:A-child-places-pennies-on-the-track-at-the-albuquerque-new-mexico-train-station-and-will-wait-for-the-southwest-limited-to-flatten-them-as-a-souvenir-june-1974_7158191496_o.jpg), no known copyright restrictions.

All other sample images are in the public domain.

</details>

## Contributing

See the [contributing guide](CONTRIBUTING.md) for local setup, tests and workflow checks. Please [report security issues privately](SECURITY.md).

## License

Photo Finish is licensed under [GPL-3.0-or-later](LICENSE), the same license as ComfyUI.

<p align="center">
  <a href="#top"><img src="docs/images/icon.png" width="48" alt="Photo Finish"><br>Back to top</a>
</p>
