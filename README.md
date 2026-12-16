<p align="center"><img src="docs/images/icon.png" width="128" alt="Photo Finish"></p>

<h1 align="center">Photo Finish</h1>

<p align="center">
  <a href="#installation">Install</a>&emsp;
  <a href="#examples">Examples</a>&emsp;
  <a href="#nodes">Nodes</a>&emsp;
  <a href="CONTRIBUTING.md">Contributing</a>
</p>

Photo Finish is a ComfyUI custom node pack for restoring old photographs and giving scans or AI renders a natural photographic finish.

![Before and after wipe of a 1907 Swedish family portrait restored and colorized with Photo Finish](docs/images/hero.webp)

*A 1907 Swedish family portrait repaired and colorized with Fibo 2 (prompt written with Claude) in [example 06](docs/examples.md#06-restore-a-damaged-family-photo). Color Only kept fine detail from the scan everywhere except the flaked areas; five faces score 0.84 to 0.98 against the original, and QA Gate flags the reconstructed sixth face.*

- **Finish.** Five Smart nodes measure each image first, then pull color balance, tone, saturation, halation, and film grain toward consistent targets.
- **Restore.** Straighten angled shots of prints, write Fibo 2 prompts, sample about 2.6× faster, keep original faces and detail under AI color, and check face similarity.
- **Review and publish.** Batch a folder of scans, approve results by eye or at a face-score threshold, toggle optional branches, and export web-ready files.

## Installation

### ComfyUI-Manager

Search for **Photo Finish** in ComfyUI-Manager, install it, and restart ComfyUI.

<details>
<summary>Install blocked when ComfyUI runs with <code>--listen</code>?</summary>

When ComfyUI listens on the network (for example with `--listen 0.0.0.0`), ComfyUI-Manager blocks registry packs whose security scan raised a flag. To allow this pack, add `photo-finish` on its own line in `nodepack-whitelist.list` next to `config.ini` inside `ComfyUI/user/__manager/`.

</details>

### Manual install

Clone the repository into `ComfyUI/custom_nodes/` and install `requirements.txt` with ComfyUI's Python environment. The only extra Python package it adds is `anthropic`, used if you pick Claude to write edit prompts.

```sh
cd ComfyUI/custom_nodes
git clone https://github.com/bardisty/comfyui-photo-finish.git
cd comfyui-photo-finish
pip install -r requirements.txt   # run using ComfyUI's Python
```

### Models and first-run downloads

- **No diffusion or vision models needed.** All five Smart finishing nodes, Perspective Correct, Color Only (with `remove_damage` off), and most pipeline nodes run with no model downloads.
- **Fibo 2 restoration workflows.** ComfyUI's missing-models dialog and the workflow notes link to [Fibo 2 Dev](https://huggingface.co/Comfy-Org/Fibo-2.0) and [Qwen3.5 9B](https://huggingface.co/Comfy-Org/MOSS-Image). Workflows run locally with Qwen3.5 9B by default, with no API key required. To use Claude instead, set `provider` to `claude` in **Fibo Edit Prompt**; this sends a resized copy of your photo to the Anthropic API and may incur charges (see [API key setup](docs/nodes.md#fibo-edit-prompt)).
- **Face detection and scoring.** Face scoring and `remove_damage` download lightweight YuNet weights from GitHub and FaceNet (~110 MB, SHA-256 verified) into `models/facenet/` on first run (see [weight details](docs/nodes.md#face-identity-check)).

> [!WARNING]
> The FaceNet weights were trained on the VGGFace2 dataset, which is licensed for non-commercial research only. Check whether those terms fit your use case before using face scoring commercially.

## Examples

Open the [example workflows](examples) under `photo-finish` (or `comfyui-photo-finish` for manual clones) in ComfyUI's template browser, or drag any `.json` onto the canvas. Each workflow opens with a note linking to its own sample photo and models.

1. Registry installs omit sample photos to keep the package small. To grab them all at once, download the [repository ZIP](https://github.com/bardisty/comfyui-photo-finish/archive/refs/heads/main.zip) and copy the **contents** of `examples/media/` into `ComfyUI/input/`, keeping the `shoebox/` folder intact.
2. With no node selected, open **Favorited inputs** in the properties panel for each workflow's main controls and editable web captions.

Compare sliders need **Nodes 2.0** (`Settings > Comfy > Nodes 2.0 > Modern Node Design`). Runtimes below were measured on an RTX 5080.

### No diffusion or vision models

| Example (guide & JSON) | What it shows | Time |
| --- | --- | --- |
| [01 Finish a faded print](docs/examples.md#01-finish-a-faded-print) ([JSON](examples/01_finish_a_faded_print.json)) | Neutralize yellowing, restore deep blacks, and target medium-format grain | ~20 s |
| [03 Finish a generated image](docs/examples.md#03-finish-a-generated-image) ([JSON](examples/03_finish_a_generated_image.json)) | Add 35mm grain, shadow depth, and subtle halation to an AI render | A few seconds |
| [04 Straighten a phone photo of a framed print](docs/examples.md#04-straighten-a-phone-photo-of-a-framed-print) ([JSON](examples/04_straighten_a_phone_photo_of_a_framed_print.json)) | Straighten an angled phone shot and clear glass tint and haze | A few seconds |
| [08 Keep the original faces in any restoration](docs/examples.md#08-keep-the-original-faces-in-any-restoration) ([JSON](examples/08_keep_the_original_faces_in_any_restoration.json)) | Recover original scan detail and compare face scores on any restoration (downloads FaceNet and YuNet on first run) | ~8 s |
| [10 Restore the color of a faded color photo](docs/examples.md#10-restore-the-color-of-a-faded-color-photo) ([JSON](examples/10_restore_the_color_of_a_faded_color_photo.json)) | Remove uneven dye fade from old color prints and slides | A few seconds |

<p align="center">
  <img src="docs/images/generated_crop.jpg" width="680" alt="100% crop of a generated woman at a cafe comparing the raw render with Photo Finish">
</p>
<p align="center"><em>100% crop of a clean AI render before and after Smart Tone, Saturation, Halation, and 35mm Grain (<a href="docs/examples.md#03-finish-a-generated-image">example 03</a>).</em></p>

<p align="center">
  <img src="docs/images/corner_pin.webp" width="540" alt="Perspective Correct editor straightening an angled phone photo of a framed print">
</p>
<p align="center"><em>Drag the four corner handles on Perspective Correct to flatten prints shot at an angle (<a href="docs/examples.md#04-straighten-a-phone-photo-of-a-framed-print">example 04</a>).</em></p>

### AI restoration and outpainting

Requires [Fibo 2 Dev](https://huggingface.co/Comfy-Org/Fibo-2.0) and local [Qwen3.5 9B](https://huggingface.co/Comfy-Org/MOSS-Image) (or an Anthropic API key).

| Example (guide & JSON) | What it shows | Time |
| --- | --- | --- |
| [02 Restore and colorize a cabinet card](docs/examples.md#02-restore-and-colorize-a-cabinet-card) ([JSON](examples/02_restore_and_colorize_a_cabinet_card.json)) | Crop a card mount, restore with Fibo Fast Sampling and Color Only, and score faces | ~3 min |
| [06 Restore a damaged family photo](docs/examples.md#06-restore-a-damaged-family-photo) ([JSON](examples/06_restore_a_damaged_family_photo.json)) | Repair a flaked portrait with damage-aware blending and QA Gate (hero image) | ~3 min |
| [07 Restore a shoebox of photos](docs/examples.md#07-restore-a-shoebox-of-photos) ([JSON](examples/07_restore_a_shoebox_of_photos.json)) | Batch a folder of scans with face-score auto-approval and review triage | ~3 min / photo |
| [09 Restore a damaged photo without colorizing it](docs/examples.md#09-restore-a-damaged-photo-without-colorizing-it) ([JSON](examples/09_restore_a_damaged_photo_without_colorizing_it.json)) | Repair flaking and scratches while keeping the scan's black-and-white tones | ~3 min |
| [11 Extend a tightly cropped photo](docs/examples.md#11-extend-a-tightly-cropped-photo) ([JSON](examples/11_extend_a_tightly_cropped_photo.json)) | Outpaint all four sides of a tightly framed portrait with border detection | ~3 min |

<p align="center">
  <img src="docs/images/color_only.jpg" width="680" alt="Comparison of two faces from the 1903 cabinet card across the scan, Fibo 2 output, and Color Only output">
</p>
<p align="center"><em>Color Only keeps the scan's real eyes, skin texture, and expressions while taking color and repairs from Fibo 2 (<a href="docs/examples.md#02-restore-and-colorize-a-cabinet-card">example 02</a>).</em></p>

### Review, animate, and publish

[05 Approve, animate and publish a restored photo](docs/examples.md#05-approve-animate-and-publish-a-restored-photo) ([JSON](examples/05_approve_animate_and_publish.json), ~9 min) walks through two interactive QA gates, a 768p-to-hi-res video pass, and web gallery export. It uses my [MiniMax H3 Pro](https://github.com/bardisty/comfyui-minimax-h3-pro) pack (v0.7.0+) and H3 models; the restored portrait is included in `examples/media/`, so Fibo 2 isn't needed.

[12 Approve held photos from a batch](docs/examples.md#12-approve-held-photos-from-a-batch) ([JSON](examples/12_approve_held_photos_from_a_batch.json), seconds per photo) is the review pass for example 07: it loads each photo QA Gate held back with its saved take, so you approve it and write the final and web files without sampling again.

<p align="center">
  <img src="docs/images/qa_gate.webp" width="500" alt="Selecting a face score in QA Gate, comparing before and after restoration, and returning to the group portrait">
</p>
<p align="center"><em>Click any face score in QA Gate to zoom in with a before-and-after slider before approving (<a href="docs/examples.md#05-approve-animate-and-publish-a-restored-photo">example 05</a>).</em></p>

### More before-and-after results

| [Faded color slide (10)](docs/examples.md#10-restore-the-color-of-a-faded-color-photo) | [Shoebox batch triage (07)](docs/examples.md#07-restore-a-shoebox-of-photos) | [4-side outpainting (11)](docs/examples.md#11-extend-a-tightly-cropped-photo) |
| :---: | :---: | :---: |
| [![1974 faded slide before and after faded color print mode](docs/images/faded_color.jpg)](docs/examples.md#10-restore-the-color-of-a-faded-color-photo) | [![Four shoebox scans above their auto-approved and held results](docs/images/shoebox.jpg)](docs/examples.md#07-restore-a-shoebox-of-photos) | [![1917 studio portrait padded and extended on all four sides](docs/images/extend.jpg)](docs/examples.md#11-extend-a-tightly-cropped-photo) |

> **[Browse all 12 before-and-after walkthroughs in the Examples guide →](docs/examples.md)**
> Includes faded prints, 1974 color slides, damage-mask blends, black-and-white repair, 4-side outpainting, shoebox batching, and animation.

## Nodes

See the **[node reference](docs/nodes.md)** for settings, Fibo Fast Sampling benchmarks, and QA Gate controls. Every node also includes hover tooltips inside ComfyUI.

### Finishing

Chain these five nodes in order, placing Smart Grain last after any resizing. Each prints what it measured and changed on the node.

![The five finishing nodes chained after Load Image, each showing its settings and report](docs/images/node_finishing.webp)

| Node | What it does |
| --- | --- |
| [Smart Color Balance](docs/nodes.md#smart-color-balance) | Neutralizes color casts in linear light, with a `faded color print` mode for uneven dye fade. |
| [Smart Tone](docs/nodes.md#smart-tone) | Pulls black and white points toward target OKLab lightness with smooth roll-off. |
| [Smart Saturation](docs/nodes.md#smart-saturation) | Pulls overall colorfulness toward a target (or a `reference` photo) while protecting skin tones. |
| [Smart Halation](docs/nodes.md#smart-halation) | Adds film's red-orange glow past bright highlight edges, scaled to look the same at any resolution. |
| [Smart Grain](docs/nodes.md#smart-grain) | Adds only the grain the image is missing, sized for a film format and ISO. |

### Restoration

| Node | What it does |
| --- | --- |
| [Perspective Correct](docs/nodes.md#perspective-correct) | Interactive 4-corner straightening and mount cropping that estimates the original print ratio, or finds a print's corners automatically on a flatbed scan or card mount. Straightens drawn masks along with the photo. |
| [Describe Scene Colors](docs/nodes.md#describe-scene-colors) | Describes the scene's natural colors for restoration models that take plain text. |
| [Fibo Edit Prompt](docs/nodes.md#fibo-edit-prompt) | Writes a structured JSON (VGL) caption and edit instruction for Fibo 2 via a local vision model or Claude. |
| [Fibo Fast Sampling](docs/nodes.md#fibo-fast-sampling) | Speeds up 50-step Fibo 2 sampling (~2.6× on `balanced`) via flow forecasting, CFG reuse, and optional sparse attention. |
| [Color Only](docs/nodes.md#color-only) | Keeps original faces, hair, and intact detail from the scan under an AI restoration's color and shading. Hand-drawn repair and protect masks, a print-tone mode that keeps a sepia print's tint, and a texture fade into outpainted margins. |
| [Face Identity Check](docs/nodes.md#face-identity-check) | Compares grayscale FaceNet embeddings between scan and result, flagging changed, missing, or added faces. |

### Pipeline

| Node | What it does |
| --- | --- |
| [Load Photo From Folder](docs/nodes.md#load-photo-from-folder) | Loads one photo per run in alphabetical order, plus any matching `.txt` notes. Can skip photos already finished, to resume a batch, or load only the ones QA Gate held, with their saved take. |
| [Output Names](docs/nodes.md#output-names) | Builds matching filename prefixes so each photo's finals, intermediates, web exports, and review shots stay in one folder. |
| [QA Gate](docs/nodes.md#qa-gate) | Pauses for interactive before/after and face-score review, with seed rerolls and batch auto-approval. Its `qa` output records how each photo was approved. |
| [QA Video Gate](docs/nodes.md#qa-video-gate) | Pauses to review video clips with audio before running a slower upscale pass. |
| [Web Export](docs/nodes.md#web-export) | Writes before/after stills at matching dimensions, a JSON manifest (versioned, with QA Gate's approval record), and optionally a fast-start H.264 video and poster. |
| [Run If](docs/nodes.md#run-if) | Toggles an optional branch so skipped upstream and downstream nodes don't run. |

## Photo credits

<details>
<summary>Sample image attributions (8 archival photographs)</summary>

- Cabinet card of a mother and two children: Koene & Co., Batavia, 28 September 1903, via the [Rijksmuseum](https://commons.wikimedia.org/wiki/File:Portret_van_vermoedelijk_een_moeder_met_haar_twee_kinderen,_RP-F-F18867.jpg).
- Wedding party: 1920 to 1930, via the [State Library of Queensland](https://www.flickr.com/photos/statelibraryqueensland/8471996650/) on Flickr Commons.
- Wallin family portrait: Carl Jette, around 1907, via [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Sofia_Jansdotter_Wallin_family.jpg).
- Lu Yuye and her classmates: Peng Ruilin, Taiwan, 1931 to 1935, via [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Portrait_photo_of_Lu_Yuye_with_classmates.jpg).
- Two women in Miaoli: Zhang A-xiang, Taiwan, 1940 to 1945, via [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Women_in_dresses_in_By%C5%8Dritsu.jpg).
- Family with three children: J. C. Knowles Collection at the [State Archives of North Carolina](https://www.flickr.com/photos/north-carolina-state-archives/8720643985/), no known copyright restrictions.
- Francelia Billington, American film actress: 1917, J. Willis Sayre Collection of Theatrical Photographs, via [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Actress_Francelia_Billington_(SAYRE_7602).jpg).
- Child laying pennies on a railroad track in Albuquerque: Charles O'Rear for the EPA's DOCUMERICA project, June 1974, US National Archives, via [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:A-child-places-pennies-on-the-track-at-the-albuquerque-new-mexico-train-station-and-will-wait-for-the-southwest-limited-to-flatten-them-as-a-souvenir-june-1974_7158191496_o.jpg), no known copyright restrictions.

All other sample images are in the public domain.

</details>

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for local setup, running the pytest and Hypothesis test suite, and checking example workflows.

## License

Licensed under GPL-3.0-or-later, the same license as ComfyUI. See [LICENSE](LICENSE).
