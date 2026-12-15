<p align="center"><img src="docs/images/icon.png" width="128" alt="Photo Finish"></p>

<h1 align="center">Photo Finish</h1>

<p align="center">
  <a href="#installation">Install</a>&emsp;
  <a href="#examples">Examples</a>&emsp;
  <a href="#nodes">Nodes</a>&emsp;
  <a href="#credentials">Credentials</a>
</p>

Photo Finish is a ComfyUI custom node pack for restoring old photographs and giving scans or AI renders a natural photographic finish.

Grading nodes shouldn't need re-tuning for every photo, and AI restoration shouldn't turn real people into strangers. The Smart finishing nodes measure each image first and pull color balance, tone, saturation, halation, and film grain toward consistent targets. The restoration nodes flatten angled shots of prints, write structured edit prompts for Fibo 2, preserve original fine detail underneath AI colorization and repairs, and check whether faces still match. Pipeline nodes round out the pack with folder batching, interactive approval gates, conditional switches, and web exports.

![Before and after wipe of a 1907 Swedish family portrait restored and colorized with Photo Finish](docs/images/hero.webp)

*A 1907 Swedish family portrait repaired and colorized with Fibo 2 in [example 06](#restore-a-damaged-family-photo). Color Only kept fine detail from the scan everywhere except the flaked areas; five of the six faces score 0.84 to 0.98 against the original.*

## Installation

### ComfyUI-Manager

Search for **Photo Finish** in ComfyUI-Manager, install it, and restart ComfyUI.

> [!IMPORTANT]
> If ComfyUI listens on your network (for example with `--listen 0.0.0.0`), ComfyUI-Manager blocks registry packs whose security scan raised a flag. To allow this pack, add `photo-finish` on its own line in `nodepack-whitelist.list` next to `config.ini` inside `ComfyUI/user/__manager/`.

### Manual install

Clone the repository into `ComfyUI/custom_nodes/` and install `requirements.txt` with ComfyUI's Python environment. The only extra Python package it adds is `anthropic`, used if you pick Claude to write edit prompts.

```sh
cd ComfyUI/custom_nodes
git clone https://github.com/bardisty/comfyui-photo-finish.git
cd comfyui-photo-finish
pip install -r requirements.txt   # run using ComfyUI's Python
```

### Models and first-run downloads

The Smart finishing nodes, Perspective Correct, and most pipeline nodes don't need any models.

- **Vision models for prompts.** Describe Scene Colors and Fibo Edit Prompt run with a local vision model loaded through `Load CLIP` (such as Qwen3.5 9B). Fibo Edit Prompt can also call Claude through the Anthropic API instead; see [Credentials](#credentials).
- **Face detection and scoring.** Face Identity Check and QA Gate (when scoring faces) download FaceNet weights (about 110 MB) and kornia's lightweight YuNet face detector on first run. Fibo Edit Prompt (with `subject_detail` set to `auto`) and Color Only (with `remove_damage` enabled) also download YuNet. See [Face recognition weights](#face-recognition-weights) for cache paths and licensing.

## Examples

The example workflows are in [examples/](examples) and also show up in ComfyUI's template browser under `photo-finish`. Sample photos are hosted in [examples/media/](https://github.com/bardisty/comfyui-photo-finish/tree/main/examples/media) on GitHub because registry installs leave them out to keep the package small. Since GitHub doesn't download individual folders directly, the quickest way to grab all of them is the [repository zip](https://github.com/bardisty/comfyui-photo-finish/archive/refs/heads/main.zip). Copy the images straight into `ComfyUI/input/` (with the `shoebox` subfolder at `ComfyUI/input/shoebox/`). Then drag any workflow JSON onto the ComfyUI canvas, or open it from the template browser.

> [!TIP]
> With no node selected, open **Favorited inputs** in the properties panel to find the main controls, including editable web captions. Drag crop handles directly on **Perspective Correct**. ComfyUI’s missing-models dialog and the model notes link to the required files.

| Node color | What it does |
| --- | --- |
| **🔵 Blue** | Start with **Change:** nodes to adapt the example. |
| **🟢 Green** | Check temporary previews and comparisons. |
| **🔴 Red** | Save files to the output folder. |
| **🟠 Orange** | Run the sampler to generate or refine the result. |
| **⚫ Black** | Load models and weights. |
| **⚙️ Gray** | Process the image or route data between steps. |
| **🟤 Brown** | Read setup instructions and troubleshooting tips. |

### Choose a workflow

| Workflow | Highlights | Requirements | Time |
| --- | --- | --- | --- |
| [01 Finish a faded print](#finish-a-faded-print) ([JSON](examples/01_finish_a_faded_print.json)) | Smart finishing chain | None | ~20 s |
| [02 Restore and colorize a cabinet card](#restore-and-colorize-a-cabinet-card) ([JSON](examples/02_restore_and_colorize_a_cabinet_card.json)) | Perspective Correct, Fibo Edit Prompt, Fibo Fast Sampling, Color Only, Face Identity Check | Fibo 2, Qwen3.5 9B | ~3 min |
| [03 Finish a generated image](#finish-a-generated-image) ([JSON](examples/03_finish_a_generated_image.json)) | Smart Tone, Saturation, Halation, Grain | None | A few seconds |
| [04 Straighten a phone photo of a framed print](#straighten-a-phone-photo-of-a-framed-print) ([JSON](examples/04_straighten_a_phone_photo_of_a_framed_print.json)) | Perspective Correct, Smart finishing | None | A few seconds |
| [05 Approve, animate and publish a restored photo](#approve-animate-and-publish-a-restored-photo) ([JSON](examples/05_approve_animate_and_publish.json)) | QA Gate, QA Video Gate, Run If, Web Export | [MiniMax H3 Pro](https://github.com/bardisty/comfyui-minimax-h3-pro) v0.7.0+, H3 models | ~9 min |
| [06 Restore a damaged family photo](#restore-a-damaged-family-photo) ([JSON](examples/06_restore_a_damaged_family_photo.json)) | Full scan-to-web restoration with Fibo Fast Sampling and Color Only damage removal | Fibo 2, Qwen3.5 9B (or an Anthropic API key) | ~3 min |
| [07 Restore a shoebox of photos](#restore-a-shoebox-of-photos) ([JSON](examples/07_restore_a_shoebox_of_photos.json)) | Batch folder restoration with auto-approval and review triage | Fibo 2, Qwen3.5 9B (or an Anthropic API key) | ~3 min / photo |
| [08 Keep the original faces in any restoration](#keep-the-original-faces-in-any-restoration) ([JSON](examples/08_keep_the_original_faces_in_any_restoration.json)) | Color Only and Face Identity Check on any restored photo | None | ~8 s |
| [09 Restore a damaged photo without colorizing it](#restore-a-damaged-photo-without-colorizing-it) ([JSON](examples/09_restore_a_damaged_photo_without_colorizing_it.json)) | Example 06's repair, kept black and white | Fibo 2, Qwen3.5 9B (or an Anthropic API key) | ~3 min |
| [10 Restore the color of a faded color photo](#restore-the-color-of-a-faded-color-photo) ([JSON](examples/10_restore_the_color_of_a_faded_color_photo.json)) | Smart Color Balance's faded color print mode | None | A few seconds |
| [11 Extend a tightly cropped photo](#extend-a-tightly-cropped-photo) ([JSON](examples/11_extend_a_tightly_cropped_photo.json)) | Pad Image outpainting on all four sides | Fibo 2, Qwen3.5 9B (or an Anthropic API key) | ~3 min |

> [!NOTE]
> The before-and-after compare slider at the end of most examples needs **Nodes 2.0** (`Settings > Comfy > Nodes 2.0 > Modern Node Design`). On the classic canvas it renders a placeholder, while the Save Image node next to it still shows the result. All runtimes above were measured on an RTX 5080.
>
> The Fibo examples write their edit prompts with the local Qwen3.5 9B, which needs no API key. The results on this page were made with Claude writing the prompts, which gives better captions: set `provider` to `claude` in Fibo Edit Prompt to get the same (see [Credentials](#credentials)).

### Finish a faded print

[01_finish_a_faded_print.json](examples/01_finish_a_faded_print.json) runs with no models. It takes a yellowed 1920s wedding portrait with washed-out shadows, neutralizes the cast, brings back deep blacks, and targets medium-format film grain.

![Before and after wipe of a yellowed 1920s wedding portrait and the finished result](docs/images/example_print.webp)

Every Smart node prints what it measured and changed in a report box right on the node. On this print, Smart Color Balance applied RGB gains of `0.88`, `1.01`, and `1.17`, and Smart Tone, at full strength here, lowered the black point from `0.169` to `0.033`. Smart Saturation and Smart Grain saw that the photo is nearly monochrome and already grainier than the target, so both stayed out of the way.

### Restore and colorize a cabinet card

In [02_restore_and_colorize_a_cabinet_card.json](examples/02_restore_and_colorize_a_cabinet_card.json), Perspective Correct crops a 1903 cabinet card off its mount, Fibo Edit Prompt generates a structured prompt with a local vision model, and Fibo 2 restores and colorizes the portrait at up to 3.3 MP. The Smart nodes finish the image, and Face Identity Check compares each face against the original scan.

![Before and after wipe of a faded 1903 cabinet card of a mother and two children](docs/images/example_card.webp)

<details>
<summary>Workflow graph</summary>

![Cabinet card restoration workflow in ComfyUI](docs/images/workflow_restore.png)

</details>

On its own, Fibo 2 redraws the entire photo, faces included. **Use Color Only** is enabled by default, so Color Only takes color and broad light and shade from Fibo while pulling fine detail directly from the full-resolution scan. Faces keep their exact features and expressions, and because `remove_damage` is also on, Color Only still uses Fibo's repairs wherever spots and scratches were cleaned up. Turn **Use Color Only** off if you'd rather finish Fibo's redraw directly. Either way, the workflow saves Fibo's raw output alongside the finished image.

![Comparison of two faces from the cabinet card across the scan, Fibo 2 output, and Color Only output](docs/images/color_only.jpg)

![Finished cabinet card with Face Identity Check boxes and similarity scores](docs/images/face_check.jpg)

This workflow needs Fibo 2 Dev, its text encoder, and `flux2-vae` from [Comfy-Org/Fibo-2.0](https://huggingface.co/Comfy-Org/Fibo-2.0), along with Qwen3.5 9B from [Comfy-Org/MOSS-Image](https://huggingface.co/Comfy-Org/MOSS-Image).

### Finish a generated image

Most AI renders look too sterile to pass as photographs. The Z-Image Turbo render in [03_finish_a_generated_image.json](examples/03_finish_a_generated_image.json) is a typical case. Its flat regions carry only a sixth of the fine texture of 35mm ISO 400 film, and its darkest shadows stop at a milky `0.119`.

![Before and after wipe of a generated woman at a cafe at dusk](docs/images/example_generated.webp)

Smart Grain supplies the missing 35mm ISO 400 grain, Smart Tone lowers the black point to `0.084`, and Smart Halation puts a faint red-orange glow around the bright lights. Smart Color Balance is omitted because a clean render has no unwanted color cast, and neutralizing a dusk scene would only cool down its warm lighting.

![100% crop of the face comparing the raw render with Photo Finish](docs/images/generated_crop.jpg)

### Straighten a phone photo of a framed print

Plenty of old prints hang behind glass on a wall instead of ever reaching a scanner. In [04_straighten_a_phone_photo_of_a_framed_print.json](examples/04_straighten_a_phone_photo_of_a_framed_print.json), dragging the four corner handles in Perspective Correct onto the visible edges of the print straightens an angled phone shot back into a square-on print.

![Perspective Correct editor straightening an angled phone photo of a framed print](docs/images/corner_pin.webp)

![Angled phone photo of a framed pilot portrait beside the straightened and finished print](docs/images/example_framed.jpg)

With `aspect_ratio` on auto, Perspective Correct recovers the true print proportions from the perspective geometry and snaps to a standard `3.5x5` ratio. Smart Color Balance removes the warm tint picked up from the glass and room light, and Smart Tone clears most of the glare haze.

### Approve, animate and publish a restored photo

[05_approve_animate_and_publish.json](examples/05_approve_animate_and_publish.json) animates the restored 1903 portrait from example 02 using nodes from my [MiniMax H3 Pro](https://github.com/bardisty/comfyui-minimax-h3-pro) pack. It needs v0.7.0 or later, which adds the **Fast Sampling** node the workflow uses to speed up both video passes. Because video rendering and upscaling take time, the workflow pauses twice for your review before starting the slow stages.

![Animated clip of the restored 1903 portrait of a mother and her two children](docs/images/example_animate.webp)

In **QA Gate**, click a face score to inspect that face up close. Drag the divider to compare the scan with the restoration, then click **Full photo** to return to the group.

![Selecting the mother's score of 0.97 in QA Gate, comparing her face before and after restoration, and returning to the family portrait](docs/images/qa_gate.webp)

Click **Approve & continue** to start the 5-second, 768p first pass. **QA Video Gate** then plays that clip with its audio. From there you can approve it to run the hi-res pass, click **New seed & run** for another take, or switch off the hi-res branch using **Run If**. At the end, **Web Export** writes the matched stills, streamable MP4, poster frame, and JSON manifest.

Because the restored portrait is already included in `examples/media/`, you don't need Fibo 2 for this workflow. Links to the MiniMax H3 models are inside the workflow notes.

### Restore a damaged family photo

[06_restore_a_damaged_family_photo.json](examples/06_restore_a_damaged_family_photo.json) produced the hero image at the top of this page. It takes a badly flaked 1907 family portrait through the complete restoration and web export pipeline. Fibo Edit Prompt writes the edit prompt (here with Claude), Fibo 2 Dev repairs and colorizes the print, and Color Only keeps original faces and fine texture everywhere the paper is still intact. The final image and web files wait behind QA Gate until you approve the output.

**Known facts** help the prompt writer interpret details it might misread. Count the people, identify objects and say who is holding what. For example, “Two children are eating popsicles. The child on the left holds a popsicle near their mouth. The child on the right holds one down by their side.” Include hair, eye or clothing colors only when you know them. Include the year when you know it. An approximate date such as “circa 1907” can help the model interpret period clothing, hairstyles and objects. Save names for the web caption.

![Four-panel comparison of the father's face: flaked scan, red damage mask, Fibo 2 repair, and final blend](docs/images/family_damage.jpg)

Color Only detected damage across roughly a third of the scan and pulled Fibo's repair only in those regions. The young woman seated in front had lost most of her face to flaking, so Color Only took her entire face from Fibo and noted that in its report. QA Gate flags her similarity score at `0.34`. That's your cue to inspect her face closely before approving.

### Restore a shoebox of photos

[07_restore_a_shoebox_of_photos.json](examples/07_restore_a_shoebox_of_photos.json) runs the example 06 restoration pipeline across a whole folder of flat scans. **Load Photo From Folder** steps through one image per run. When a `.txt` file sits next to a photo with the same filename, its contents feed straight into `known_facts`. Set the ComfyUI queue batch count to the number of photos and press Run once.

![Four scans from the shoebox folder above their results: three auto-approved at 0.96+ and the Wallin family held for review at 0.53](docs/images/shoebox.jpg)

Instead of stopping on every photo, **QA Gate** auto-approves any result where every face scores `0.80` or higher and saves the finished image and web files. Anything below that threshold is held back and routed through **Run If** into a separate review file, and the batch keeps moving. In the sample folder, three portraits pass automatically at `0.96` or better, while the flaked Wallin family scan gets set aside for review with one face at `0.53`.

### Keep the original faces in any restoration

[08_keep_the_original_faces_in_any_restoration.json](examples/08_keep_the_original_faces_in_any_restoration.json) runs with no models. Give it an original scan and a restored or colorized version from any tool, and **Color Only** takes color and broad light and shade from the restoration while pulling faces, hair, and fine texture back from the full-resolution scan. With `remove_damage` enabled, it still keeps the restoration's repairs wherever dust and scratches were cleaned up. The included sample uses the Fibo 2 result from [example 02](#restore-and-colorize-a-cabinet-card).

![Close-up of the boy's face from the 1903 cabinet card: original scan, Fibo 2 restoration at 0.94, and Color Only result at 0.98](docs/images/any_restoration.jpg)

**Face Identity Check** scores every face twice so you can compare the input restoration against the Color Only output. Both versions pass because the node treats `0.80` and up as the same person (harmless differences like JPEG compression score `0.82` to `1.0`). Fibo 2's output scores `0.94` to `0.97` across the three faces, but it still smoothed the skin and redrew the eyes and brows. After Color Only, the original features come back and the faces reach `0.97` to `0.98`. The crop of the boy's face above (`0.94` to `0.98`) shows that difference much more clearly than the numbers alone. The scan's paper texture returns in the plain background too; lower `detail_size` if you want less of it.

Color Only recovers fine detail, while broader face shape and proportions still come from the restoration. If a tool reshapes or shifts someone's face, most of that change carries through. On an Ideogram 4.6 restoration of the two women from Miaoli (in the [example 07](#restore-a-shoebox-of-photos) shoebox), the lower of the two face scores only moved from `0.86` to `0.89`. When a face still scores low after Color Only, the base restoration needs another run.

To try this on your own photos, crop the scan in **Perspective Correct** to match the framing of your restoration, or click **Reset** if you restored the full scan. Beyond that, the restored image can be downscaled, stretched, or center-cropped. Color Only aligns it automatically and warns in its report if the two don't line up.

### Restore a damaged photo without colorizing it

[09_restore_a_damaged_photo_without_colorizing_it.json](examples/09_restore_a_damaged_photo_without_colorizing_it.json) repairs the same flaked 1907 family portrait as [example 06](#restore-a-damaged-family-photo) and keeps it black and white. **Fibo Edit Prompt** has its `output` set to `black and white`, so the caption describes every garment and surface by its tone (white, mid-gray, black) instead of a color, and the instruction asks Fibo for a black-and-white photograph with every tone as light or as dark as in the scan. **Color Only** has its `color` set to `none`, so the result is neutral gray, with the scan's own faces and fine detail wherever the print is intact.

![The father's face from the 1907 portrait: the flaked scan, Fibo 2's black-and-white repair, and the final result](docs/images/black_and_white.jpg)

Colorizing first and converting to gray afterward doesn't give the same result. The colorizer decides how bright each color is, so a dress that's mid-gray in the scan can come out nearly black once it has been painted dark purple. Restoring in black and white keeps the original's tones. To keep your own photo black and white in example 02 or 06, set the same two inputs, keep colors out of `known_facts`, and swap `monochrome, sepia` for `color tint, sepia` in the negative prompt.

### Restore the color of a faded color photo

[10_restore_the_color_of_a_faded_color_photo.json](examples/10_restore_the_color_of_a_faded_color_photo.json) runs with no models. The sample is a 1974 color slide whose dyes have faded unevenly, so the whole picture has turned red and magenta, with milky blacks and dull whites. **Smart Color Balance** in its `faded color print` mode moves each color channel's black and white points toward their average, which removes a cast that's different in the shadows than in the highlights, and then white-balances what's left. **Smart Tone** and **Smart Saturation** give back the contrast and some of the color.

![The 1974 slide of a child laying pennies on a railroad track: the faded scan, the default white balance mode, and the faded color print mode](docs/images/faded_color.jpg)

The default `white balance` mode applies one correction to every tone, so on a faded photo it removes only about half the cast: here it leaves `+0.014` on the OKLab red-green axis, and the platform stays yellow and the sky lavender. The faded mode brings that down to `+0.003`. Use it for prints and slides that have turned red, magenta, or yellow, and keep `white balance` for photos whose colors are meant to be strong, like a sunset, since the faded mode treats any difference between the channels as fading.

### Extend a tightly cropped photo

[11_extend_a_tightly_cropped_photo.json](examples/11_extend_a_tightly_cropped_photo.json) restores a 1917 studio portrait framed so tightly that the actress's cap touches the top edge and the post she stands on runs off the bottom, and extends it on all four sides. It's example 06's pipeline with one extra node: **Pad Image for Outpainting** adds a flat gray band around the photo. **Fibo Edit Prompt** finds the band, describes the photo without it, and tells Fibo to extend the scene into it: more painted sky above her cap, more painted sea at the sides, more of the post below. Fibo's result goes straight to the finish, so the photo and the new bands share one surface. **Use Color Only** is off here: it would bring back the scan's dust, paper texture and grain, which stop where the bands begin and show as an edge.

![The 1917 portrait padded on all four sides, the extended result, and a close-up of her cap at the top edge before and after](docs/images/extend.jpg)

Set `subject_detail` to `portrait` so the writer describes the costume even when the figure is small in the frame. **Known facts** identifies the painted sky and sea and places the horizon at knee height. In **Fibo Edit Prompt**, use `instruction` to specify what to extend at each edge. This example continues the sky above the cap, the clouds and sea on both sides, and the post and water below the shoes. The example specifies red, white and blue for the costume and lets Fibo choose how to distribute those colors. Extend where the new parts are simple, like sky, sea or a plain backdrop. Below seated people, Fibo has to invent legs and furniture. Everything outside the scan is invented and QA Gate scores only the face, so check the new bands by eye.

## Nodes

[Finishing](#finishing) (5)&emsp;[Restoration](#restoration) (6)&emsp;[Pipeline](#pipeline) (6)

### Finishing

Chain these five nodes in the order listed below, ending with Smart Grain after any resizing. Each node measures the incoming image, nudges it toward a target, and prints what it changed directly on the node.

![The five finishing nodes chained after Load Image, each showing its settings and the report from a run on a photo of a woman at a cafe](docs/images/node_finishing.webp)

#### Smart Color Balance

Neutralizes color casts by reading the tint of the most neutral pixels and applying white-balance gains in linear light. When even the most neutral pixels carry real color (such as a scene dominated by grass and sky), it lowers confidence and reduces the correction. For a faded color print or slide, set `mode` to `faded color print`. Each color channel's black and white points then move toward the three channels' average before the white balance, since fading leaves a different cast in the shadows than in the highlights (see [example 10](#restore-the-color-of-a-faded-color-photo)).

#### Smart Tone

Moves black and white points (the 0.5th and 99.5th percentiles of OKLab lightness) toward target levels with a smooth roll-off at both ends instead of hard clipping. Hue and chroma stay intact.

#### Smart Saturation

Pulls overall colorfulness (90th-percentile OKLab chroma) toward a target so muted and oversaturated photos end up consistent. Like vibrance, cuts hit the most vivid colors hardest, boosts lift muted colors most while protecting skin tones, and near-monochrome photos are left untouched. Connect an optional `reference` image to match the colorfulness of another finished photo across an album.

#### Smart Halation

Adds the red-orange glow that film produces around bright highlights. Only glow spilling past a highlight edge is added, so large blown-out skies stay white instead of turning orange, and photos without bright highlights get no glow. Because the spread is measured as a percentage of the short side, the glow looks the same at any resolution.

#### Smart Grain

Adds midtone-weighted film grain sized in millimeters for the chosen film format (`35mm`, `medium format (6x7)`, or `large format (4x5)`) and ISO (`100` to `1600`), so a preview and a high-res final look identical at print scale. It measures the fine noise already present in the flattest parts of the image and adds only the missing amount. Place it last, after any resizing.

### Restoration

#### Perspective Correct

Flattens a photo of a print shot at an angle or crops a scan off its card mount using an interactive four-handle corner editor right on the node. Connect it directly to `Load Image` to preview the photo and drag handles before running. With `aspect_ratio` on auto, it solves for the real print proportions from the perspective geometry and snaps to standard print ratios (`1:1`, `5:4`, `4:3`, `7:5`, `3.5x5`, `3:2`) when within 2.5%. The editor is shown in [Straighten a phone photo of a framed print](#straighten-a-phone-photo-of-a-framed-print).

#### Describe Scene Colors

Asks a local vision model for the natural colors of the setting (such as blue sky, green lawn, or clear water) while leaving out the people. A filter removes phrases about people, animals, clothing, painted surfaces, and vehicles, and a yes/no pass confirms sky, clouds, water, and snow before keeping them. It also spots flat padded borders from `Pad Image` and appends an outpainting instruction. Append `scene_prompt` to your main restoration prompt before encoding.

Use this node with restoration models that take a plain-text prompt. None of the example workflows include it because Fibo Edit Prompt already handles the same sky, water, and border checks for Fibo 2.

#### Fibo Edit Prompt

Writes a structured JSON (VGL) caption of the finished photo plus a short imperative edit instruction in the format Fibo 2 expects. Runs on a local vision model via `Load CLIP` or through Claude via the Anthropic API. Anything in `known_facts` overrides the model's guesses. In `auto` mode, close portraits get full detail on people, while group shots and distant scenes mention people only in general terms because describing small figures in detail encourages Fibo 2 to invent extra people. It also runs the yes/no check for sky and water and detects padded borders for outpainting. With Claude, `claude_megapixels` sets how large an image Claude sees (default 2 MP, up to about 3.58 MP). A larger image shows Claude more of the scan's detail, which often gives a better prompt, for about a cent more per prompt. Set `output` to `black and white` to repair a photo without colorizing it: the caption then describes tones instead of colors, and the instruction asks for a black-and-white photograph (see [example 09](#restore-a-damaged-photo-without-colorizing-it)). Only the built-in prompts switch; instructions you've edited are used as written.

<details>
<summary>Screenshot</summary>

<img src="docs/images/node_fibo_edit_prompt.webp" width="468" alt="Fibo Edit Prompt node with image and clip inputs, the known_facts and instruction boxes, and its advanced settings shown">

</details>

#### Fibo Fast Sampling

Speeds up 50-step Fibo 2 sampling by about 2.6× on an RTX 5080 (about 2 minutes 20 seconds instead of 6 minutes 15 seconds at 3.4 MP) with no visible loss of quality. Place it between `Load Diffusion Model` and `KSampler`. Across the smooth middle steps, it forecasts flow velocity in sigma instead of evaluating every step, reuses the guidance difference from CFG on alternating passes, and skips the negative pass on the final refinement steps when noise is low. Pick `strict` (~2.0×) for an even tighter match to stock 50-step sampling, or `off` to pass the model through unchanged. The `fast` preset (~3.5×) adds block-sparse attention tuned for Fibo 2 after the initial colorization phase (the first 20% of steps), keeping the text's gist tokens dense so colors stay true.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/fibo_fast_benchmarks_dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/images/fibo_fast_benchmarks_light.png">
  <img width="960" alt="Fibo 2 on RTX 5080. Strict clears 45 dB on both photos at 1.98x and 1.97x speed. Balanced reaches 2.68x at 49.38 dB and 2.74x at 44.79 dB. Fast reaches 3.47x and 3.63x below 45 dB. Skipping 61 of 100 CFG passes saves work across all CUDA stages." src="docs/images/fibo_fast_benchmarks_dark.png">
</picture>

#### Color Only

Combines color and broad light and shade from a colorized image with fine full-resolution detail (facial features, hair, texture) from the original, using guided filtering in OKLab so color stays clean along edges. It aligns the colorized output back to the original automatically, even if the image was stretched or center-cropped for the colorizer. With `remove_damage` enabled, it swaps in repaired detail wherever dust, scratches, cracks, or flaking were fixed, and outputs a `damage` mask showing what changed. Eyes get stricter thresholds so catchlights aren't mistaken for specks, while faces that are mostly gone are taken whole from the repair. Set `color` to `none (black and white)` for a black-and-white repair: the result keeps the same light, shade and detail in neutral gray.

#### Face Identity Check

Compares every face in the restored output with the matching face in the original using grayscale FaceNet embeddings (so colorization itself isn't counted as a change). Draws color-coded boxes and similarity scores on the `annotated` output (green for same person, yellow to check, red for likely drift), flags missing or newly added faces, and outputs `lowest_similarity` and `report`. See [Restore and colorize a cabinet card](#restore-and-colorize-a-cabinet-card) for an annotated output, or [Keep the original faces in any restoration](#keep-the-original-faces-in-any-restoration) to compare scores before and after Color Only.

### Pipeline

#### Load Photo From Folder

Loads one photo per run from a folder in alphabetical order and increments `index` automatically after each run. Queue as many runs as you have photos to process a whole directory. If a `.txt` file sits next to a photo with the same base name, its contents come out on `notes` so you can wire them into `known_facts`.

#### Output Names

Generates consistent `filename_prefix` paths for save nodes so all outputs for a photo stay in `<folder>/<photo>/`. Intermediate passes go into `work/`, web exports go into `web/`, and held batch results save under `_2_review`.

<details>
<summary>Screenshot</summary>

<img src="docs/images/node_output_names.webp" width="428" alt="Output Names node with its ten filename outputs, photo_name and folder fields, and the folder it reported">

</details>

#### QA Gate

Pauses execution until you review and approve the incoming image. The panel shows an interactive before-and-after slider (when `original` is connected), per-face similarity scores, and optional text. Click a face score to compare that face up close without the boxes. Click **Full photo** to return to the group. Double-click the preview to open the restored image in a new tab (up to 2560 pixels on the long side).

- **Approve & continue** reruns the workflow using cached results from upstream nodes.
- **New seed & run** changes the seed on the node selected in **New seed on** and reruns the workflow.
- **Load image...** replaces the current image with one from disk without rerunning upstream nodes.

**New seed on** starts at Auto, the nearest seed behind the image (usually its sampler). To get a new prompt instead, or a new seed on any other upstream node, pick that node there. **Everything upstream** changes every seed behind the gate at once, for a whole new take: a new prompt and a new image from it. The choice is saved with the workflow. Because approval matches the exact image and text fingerprint, a new seed or prompt locks the gate again.

For unattended batches, set `auto_approve_faces` to pass photos automatically when every face is judged at or above the threshold (with none missing, added, or too small to judge). The `held` boolean marks the rest so a batch can save them for review. The panel is shown during a run in [Approve, animate and publish a restored photo](#approve-animate-and-publish-a-restored-photo).

<details>
<summary>Screenshot</summary>

<img src="docs/images/node_qa_gate.webp" width="508" alt="QA Gate node before a run, with its inputs and outputs, the empty review panel, and the auto_approve_faces and min_face settings">

</details>

#### QA Video Gate

Pauses execution for video clips with audio playback, using the same approval flow as QA Gate so you can sign off on a draft pass before running a slower upscale.

#### Web Export

Writes fixed-name, web-ready files on every run: `before` and `after` stills resized to matching pixel dimensions (AVIF, WebP, or JPEG) and a `<name>.json` manifest listing them. When a `video` is connected, it also exports a fast-start H.264 MP4 and a first-frame poster image.

#### Run If

Passes `value` through only when `condition` is enabled. When it is off, nothing upstream of `value` runs and every downstream node (save nodes included) is skipped cleanly. Use it to toggle optional branches like a hi-res video pass or conditionally save held review shots.

## Credentials

When `provider` is set to `claude`, Fibo Edit Prompt checks for an Anthropic API key in this order and uses the first one found:

1. `ComfyUI/user/anthropic_api_key.txt`
2. `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` in ComfyUI's environment (restart ComfyUI after setting an environment variable so it picks up the change)
3. An `ant auth login` profile

API keys are never saved into workflows or image metadata.

## Face recognition weights

Face Identity Check and QA Gate use FaceNet (`InceptionResnetV1`) from [facenet-pytorch](https://github.com/timesler/facenet-pytorch), whose code is MIT licensed. The weights download automatically from the facenet-pytorch release on the first face comparison, pass a SHA-256 checksum check, and cache to `models/facenet/` inside your ComfyUI models folder.

> [!WARNING]
> The FaceNet weights were trained on the VGGFace2 dataset, which is licensed for non-commercial research only. Check whether those terms fit your use case before using face scoring commercially.

Face detection uses kornia's lightweight YuNet detector, which downloads its weights from GitHub on first use.

## Photo credits

- Cabinet card of a mother and two children: Koene & Co., Batavia, 28 September 1903, via the [Rijksmuseum](https://commons.wikimedia.org/wiki/File:Portret_van_vermoedelijk_een_moeder_met_haar_twee_kinderen,_RP-F-F18867.jpg).
- Wedding party: 1920 to 1930, via the [State Library of Queensland](https://www.flickr.com/photos/statelibraryqueensland/8471996650/) on Flickr Commons.
- Wallin family portrait: Carl Jette, around 1907, via [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Sofia_Jansdotter_Wallin_family.jpg).
- Lu Yuye and her classmates: Peng Ruilin, Taiwan, 1931 to 1935, via [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Portrait_photo_of_Lu_Yuye_with_classmates.jpg).
- Two women in Miaoli: Zhang A-xiang, Taiwan, 1940 to 1945, via [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Women_in_dresses_in_By%C5%8Dritsu.jpg).
- Family with three children: J. C. Knowles Collection at the [State Archives of North Carolina](https://www.flickr.com/photos/north-carolina-state-archives/8720643985/), no known copyright restrictions.
- Francelia Billington, American film actress: 1917, J. Willis Sayre Collection of Theatrical Photographs, via [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Actress_Francelia_Billington_(SAYRE_7602).jpg).
- Child laying pennies on a railroad track in Albuquerque: Charles O'Rear for the EPA's DOCUMERICA project, June 1974, US National Archives, via [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:A-child-places-pennies-on-the-track-at-the-albuquerque-new-mexico-train-station-and-will-wait-for-the-southwest-limited-to-flatten-them-as-a-souvenir-june-1974_7158191496_o.jpg), no known copyright restrictions.

All other sample images are in the public domain.

## Tests

The test suite covers the standalone modules (perspective geometry, color corrections, Color Only and damage detection, grain, halation, border padding, caption parsing, Fibo fast sampling schedules, image sizing, and Web Export path safety) without requiring ComfyUI. Most are property tests written with [Hypothesis](https://hypothesis.readthedocs.io), which generates random inputs and shrinks any failure down to a minimal case. One parity test runs `js/corner_pin.js` under `bun` or `node` to verify that the browser preview geometry matches the Python server; it skips cleanly if neither runtime is installed.

```sh
pip install pytest hypothesis   # into a Python environment with torch, numpy, and Pillow
pytest                          # from the repo root
pytest --hypothesis-profile=thorough   # 2,000 examples per test instead of 100
```

## License

Licensed under GPL-3.0-or-later, the same license as ComfyUI. See [LICENSE](LICENSE).
