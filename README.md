<h1 id="top" align="center"><img src="docs/images/banner.png" alt="Photo Finish" width="100%"></h1>

<p align="center">
  <strong>Restore old photographs without losing the faces you recognize.</strong><br>
  <a href="#installation">Install</a>&emsp;
  <a href="#examples">12 workflows</a>&emsp;
  <a href="#nodes">17 nodes</a>&emsp;
  <a href="CHANGELOG.md">What's new</a>&emsp;
  <a href="CONTRIBUTING.md">Contribute</a>
</p>

AI restoration can repair a damaged print and bring back color, but it can also redraw a familiar face. **Photo Finish** for ComfyUI combines the restoration's color and repairs with fine detail from the original scan. Built-in identity checks compare faces with the scan and flag possible changes for review.

<p align="center">
  <a href="docs/examples.md#02-restore-and-colorize-a-cabinet-card"><img src="docs/images/color_only.jpg" width="760" alt="Close-ups of the mother and child in the original scan, Fibo 2 restoration and Color Only result"></a><br>
  <em>Compare the eyes and eyebrows across each row. Color Only brings back the scan's fine detail while keeping Fibo's color and repairs.</em>
</p>

<p align="center">
  <a href="docs/examples.md#02-restore-and-colorize-a-cabinet-card"><img src="docs/images/example_card.webp" width="39%" alt="A 1903 cabinet card of a mother and two children before and after colorization"></a>
  <a href="docs/examples.md#06-restore-a-damaged-family-photo"><img src="docs/images/hero.webp" width="40.4%" alt="The 1907 Wallin family portrait before and after repairing the flaked print and adding color"></a><br>
  <em><a href="docs/examples.md#02-restore-and-colorize-a-cabinet-card">1903 cabinet card</a> and <a href="docs/examples.md#06-restore-a-damaged-family-photo">1907 Wallin family portrait</a>, restored with Fibo 2 using prompts written by Claude.</em>
</p>

In the Wallin portrait, flaking had erased much of the seated young woman's face. **Color Only** kept the scan's fine detail where the paper was intact and used Fibo's repair for her face. **QA Gate** flagged the reconstruction for review.

## Installation

Search for **Photo Finish** in **ComfyUI-Manager**, install it, then restart ComfyUI.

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

### Try a faded print

[Example 01](docs/examples.md#01-finish-a-faded-print) runs locally with **no model downloads or API key**.

1. In ComfyUI's template browser, open **01 Finish a faded print** under `photo-finish` (`comfyui-photo-finish` for manual installs). You can also drag the [workflow JSON](examples/01_finish_a_faded_print.json) onto the canvas. Either way, the example copies its sample photo, [wedding_party_1920s.jpg](https://raw.githubusercontent.com/bardisty/comfyui-photo-finish/main/examples/media/wedding_party_1920s.jpg), into `ComfyUI/input/`.
2. Click **Run** with the defaults. Check that the suits and shoes look darker and the white dresses still show detail. Find the result in `ComfyUI/output/photo_finish_examples/wedding-party-1920s/`.

> [!TIP]
> To try your own scan, change the photo in **Load Image** and its name in **Output Names**. Click an empty spot on the canvas, then open the properties panel at the top right. Its **Parameters** tab lists the main controls.
>
> For the comparison slider, enable **Settings → Comfy → Nodes 2.0 → Modern Node Design**. On the classic canvas, use the **Save Image** preview.

## Examples

Select a thumbnail or title to open its walkthrough, or **JSON** to get the workflow. Each example copies its [sample photos](examples/media/) into `ComfyUI/input/` as it opens. The [examples guide](docs/examples.md#running-the-examples) and each workflow's **Start here** group list the models it needs.

Examples **01, 03, 04 and 10** need no model downloads. To bring back the original facial details in a restoration from any tool, try [example 08](docs/examples.md#08-keep-the-original-faces-in-any-restoration).

<table>
  <tr>
    <td align="center" width="33%">
      <a href="docs/examples.md#01-finish-a-faded-print"><img src="docs/images/gallery/01.jpg" alt="Wedding portrait before and after correcting the yellow cast"><br><strong>01. Fix a faded print</strong></a><br>
      <a href="examples/01_finish_a_faded_print.json">JSON</a>
    </td>
    <td align="center" width="33%">
      <a href="docs/examples.md#02-restore-and-colorize-a-cabinet-card"><img src="docs/images/gallery/02.jpg" alt="Sepia cabinet card and colorized portrait"><br><strong>02. Colorize a portrait</strong></a><br>
      <a href="examples/02_restore_and_colorize_a_cabinet_card.json">JSON</a>
    </td>
    <td align="center" width="33%">
      <a href="docs/examples.md#03-finish-a-generated-image"><img src="docs/images/gallery/03.jpg" alt="Café portrait before and after adding 35mm grain"><br><strong>03. Finish an AI image</strong></a><br>
      <a href="examples/03_finish_a_generated_image.json">JSON</a>
    </td>
  </tr>
  <tr>
    <td align="center" width="33%">
      <a href="docs/examples.md#04-straighten-a-phone-photo-of-a-framed-print"><img src="docs/images/gallery/04.jpg" alt="Angled phone photo and straightened pilot portrait"><br><strong>04. Straighten a framed print</strong></a><br>
      <a href="examples/04_straighten_a_phone_photo_of_a_framed_print.json">JSON</a>
    </td>
    <td align="center" width="33%">
      <a href="docs/examples.md#05-approve-animate-and-publish-a-restored-photo"><img src="docs/images/gallery/05.jpg" alt="Restored family portrait and a frame from the animation"><br><strong>05. Animate a restored photo</strong></a><br>
      <a href="examples/05_approve_animate_and_publish.json">JSON</a>
    </td>
    <td align="center" width="33%">
      <a href="docs/examples.md#06-restore-a-damaged-family-photo"><img src="docs/images/gallery/06.jpg" alt="Flaked portrait and repaired face in color"><br><strong>06. Repair a family photo</strong></a><br>
      <a href="examples/06_restore_a_damaged_family_photo.json">JSON</a>
    </td>
  </tr>
  <tr>
    <td align="center" width="33%">
      <a href="docs/examples.md#07-restore-a-shoebox-of-photos"><img src="docs/images/gallery/07.jpg" alt="Two scans and their batch restorations"><br><strong>07. Restore a shoebox of photos</strong></a><br>
      <a href="examples/07_restore_a_shoebox_of_photos.json">JSON</a>
    </td>
    <td align="center" width="33%">
      <a href="docs/examples.md#08-keep-the-original-faces-in-any-restoration"><img src="docs/images/gallery/08.jpg" alt="AI restoration beside the result with original facial detail"><br><strong>08. Preserve original faces</strong></a><br>
      <a href="examples/08_keep_the_original_faces_in_any_restoration.json">JSON</a>
    </td>
    <td align="center" width="33%">
      <a href="docs/examples.md#09-restore-a-damaged-photo-without-colorizing-it"><img src="docs/images/gallery/09.jpg" alt="Flaking repaired while preserving grayscale tones"><br><strong>09. Repair in black and white</strong></a><br>
      <a href="examples/09_restore_a_damaged_photo_without_colorizing_it.json">JSON</a>
    </td>
  </tr>
  <tr>
    <td align="center" width="33%">
      <a href="docs/examples.md#10-restore-the-color-of-a-faded-color-photo"><img src="docs/images/gallery/10.jpg" alt="Faded slide and corrected colors"><br><strong>10. Recover faded colors</strong></a><br>
      <a href="examples/10_restore_the_color_of_a_faded_color_photo.json">JSON</a>
    </td>
    <td align="center" width="33%">
      <a href="docs/examples.md#11-extend-a-tightly-cropped-photo"><img src="docs/images/gallery/11.jpg" alt="Padded portrait and extended backdrop"><br><strong>11. Extend a cropped photo</strong></a><br>
      <a href="examples/11_extend_a_tightly_cropped_photo.json">JSON</a>
    </td>
    <td align="center" width="33%">
      <a href="docs/examples.md#12-approve-held-photos-from-a-batch"><img src="docs/images/gallery/12.jpg" alt="Family scan and restoration held for review"><br><strong>12. Review a photo batch</strong></a><br>
      <a href="examples/12_approve_held_photos_from_a_batch.json">JSON</a>
    </td>
  </tr>
</table>

<details>
<summary>Compare model requirements and processing times</summary>

Times are approximate, measured on an RTX 5080.

| Example | Models and prerequisites | Time |
| --- | --- | ---: |
| [01. Fix a faded print](docs/examples.md#01-finish-a-faded-print) | None | ~20 s |
| [02. Colorize a portrait](docs/examples.md#02-restore-and-colorize-a-cabinet-card) | Fibo 2, prompt writer and face models | ~3 min |
| [03. Finish an AI image](docs/examples.md#03-finish-a-generated-image) | None | Seconds |
| [04. Straighten a framed print](docs/examples.md#04-straighten-a-phone-photo-of-a-framed-print) | None | Seconds |
| [05. Animate a restored photo](docs/examples.md#05-approve-animate-and-publish-a-restored-photo) | Face models and MiniMax H3 Pro with H3 models | ~9 min |
| [06. Repair a family photo](docs/examples.md#06-restore-a-damaged-family-photo) | Fibo 2, prompt writer and face models | ~3 min |
| [07. Restore a shoebox of photos](docs/examples.md#07-restore-a-shoebox-of-photos) | Fibo 2, prompt writer and face models | ~3 min/photo |
| [08. Preserve original faces](docs/examples.md#08-keep-the-original-faces-in-any-restoration) | Face models, original scan and restoration | ~8 s |
| [09. Repair in black and white](docs/examples.md#09-restore-a-damaged-photo-without-colorizing-it) | Fibo 2, prompt writer and face models | ~3 min |
| [10. Recover faded colors](docs/examples.md#10-restore-the-color-of-a-faded-color-photo) | None | Seconds |
| [11. Extend a cropped photo](docs/examples.md#11-extend-a-tightly-cropped-photo) | Fibo 2, prompt writer and face models | ~3 min |
| [12. Review a photo batch](docs/examples.md#12-approve-held-photos-from-a-batch) | Face models and held photos from 07 | Seconds/photo |

Fibo 2 workflows run locally by default, with no API key. ComfyUI's missing-models dialog links to [Fibo 2 Dev, its text encoder and VAE](https://huggingface.co/Comfy-Org/Fibo-2.0) and [Qwen3.5 9B](https://huggingface.co/Comfy-Org/MOSS-Image), which writes the edit prompt.

Example 05 also needs [MiniMax H3 Pro](https://github.com/bardisty/comfyui-minimax-h3-pro) v0.7.0 or later and the H3 models linked in the workflow.

To use Claude for prompts, [set up an API key](docs/nodes.md#fibo-edit-prompt) and set `provider` to `claude` in **Fibo Edit Prompt**. This sends a resized copy of your photo and the prompt to the Anthropic API and may incur charges. Bypass the **Vision model** loader (select it and press Ctrl+B) to skip the 7.3 GB Qwen3.5 9B download, which ComfyUI otherwise asks for before a run.

</details>

<details>
<summary>Where the sample photos go</summary>

The pack ships its sample photos in [examples/media/](examples/media/). Opening an example copies the ones it uses into `ComfyUI/input/`, and examples 07 and 12 copy the four scans in `examples/media/shoebox/` and their text files into `ComfyUI/input/photo_finish_examples/shoebox/`. A file that's already there is left as it is. To place the photos without opening the examples, copy them from the pack's folder in `ComfyUI/custom_nodes/`: the files at the top of `examples/media/`, plus `shoebox/wallin_family_1907.jpg` for examples 06 and 09, go into `ComfyUI/input/`, and the contents of `examples/media/shoebox/` go into `ComfyUI/input/photo_finish_examples/shoebox/`.

</details>

<details>
<summary id="face-model-downloads">Face model downloads</summary>

**Face detection** downloads YuNet from GitHub on first use. This includes **Color Only** with `remove_damage` enabled and **Fibo Edit Prompt** with `subject_detail` set to `auto`.

**Face scoring** in **Face Identity Check** and **QA Gate** also downloads FaceNet (~110 MB), verifies its SHA-256 checksum and caches it in `models/facenet/`. See [weight details](docs/nodes.md#face-identity-check).

**License warning.** The FaceNet weights were trained on the VGGFace2 dataset, which is licensed for non-commercial research only. Check whether those terms fit your use case before using face scoring commercially.

</details>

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
  <em>In <a href="docs/examples.md#07-restore-a-shoebox-of-photos">example 07</a>, QA Gate saved three portraits and held the fourth. <a href="docs/examples.md#12-approve-held-photos-from-a-batch">Example 12</a> opens the saved result for review without running Fibo again.</em>
</p>

| Node | What it does |
| --- | --- |
| [Load Photo From Folder](docs/nodes.md#load-photo-from-folder) | Loads one photo and its matching `.txt` notes per run. Resume a batch or revisit held photos. |
| [Output Names](docs/nodes.md#output-names) | Keeps each photo's intermediate files, review copies and final exports together with consistent filenames. |
| [QA Gate](docs/nodes.md#qa-gate) | Pauses for a before-and-after comparison or auto-approves by face score. Records how each photo was approved. |
| [QA Video Gate](docs/nodes.md#qa-video-gate) | Lets you watch a clip with audio and request another take before upscaling. |
| [Web Export](docs/nodes.md#web-export) | Writes matched before-and-after stills, a JSON manifest with review and repair details, and optional H.264 video and poster. |
| [Run If](docs/nodes.md#run-if) | Skips an optional branch, including upstream work needed only by that branch. |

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

See the [contributing guide](CONTRIBUTING.md) for local setup, tests and workflow checks. Please [report security issues privately](SECURITY.md).

## License

Photo Finish is licensed under [GPL-3.0-or-later](LICENSE), the same license as ComfyUI.

<p align="center">
  <a href="#top"><img src="docs/images/icon.png" width="48" alt="Photo Finish"><br>Back to top</a>
</p>
