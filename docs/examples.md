# Examples

[Back to README](../README.md)&emsp;[Node reference](nodes.md)

[No diffusion or vision models](#no-diffusion-or-vision-models) (01, 03, 04, 08, 10)&emsp;[AI restoration and outpainting](#ai-restoration-and-outpainting) (02, 06, 07, 09, 11)&emsp;[Review, animate, and publish](#review-animate-and-publish) (05, 12)

## Running the examples

1. Download the [repository ZIP](https://github.com/bardisty/comfyui-photo-finish/archive/refs/heads/main.zip) and extract it, or grab individual files from [examples/media/](https://github.com/bardisty/comfyui-photo-finish/tree/main/examples/media).
2. Copy the **contents** of `examples/media/` into `ComfyUI/input/`. Keep the `shoebox` folder intact so its photos and matching `.txt` notes land in `ComfyUI/input/shoebox/`.
3. Open a workflow under `photo-finish` (or `comfyui-photo-finish` for manual clones) in ComfyUI's template browser, or drag any `.json` file from [examples/](../examples) onto the canvas.

Each workflow includes setup instructions, model links where needed, and a node color legend on the canvas. With no node selected, open **Favorited inputs** in the properties panel to find the main controls and editable web captions.

> [!NOTE]
> The before-and-after compare slider at the end of most workflows needs **Nodes 2.0** (`Settings > Comfy > Nodes 2.0 > Modern Node Design`). On the classic canvas it renders a placeholder, while the Save Image node next to it still shows the result.
>
> The Fibo workflows default to local Qwen3.5 9B with no API key required. [Example 11](#11-extend-a-tightly-cropped-photo) shows a result from that setup. Most other Fibo results on this page used Claude. To try Claude, set `provider` to `claude` in **Fibo Edit Prompt** (see [API key setup](nodes.md#fibo-edit-prompt)).

## No diffusion or vision models

### 01 Finish a faded print

[01_finish_a_faded_print.json](../examples/01_finish_a_faded_print.json) runs with no models. It takes a yellowed 1920s wedding portrait with washed-out shadows, neutralizes the cast, brings back deep blacks, and targets medium-format film grain.

![Before and after wipe of a yellowed 1920s wedding portrait and the finished result](images/example_print.webp)

Every Smart node prints what it measured and changed on the node. Here, [Smart Color Balance](nodes.md#smart-color-balance) removes the yellow cast and [Smart Tone](nodes.md#smart-tone) pulls the washed-out shadows down to black. [Smart Saturation](nodes.md#smart-saturation) and [Smart Grain](nodes.md#smart-grain) see that the photo is nearly monochrome and already grainier than the target, so both stay out of the way.

### 03 Finish a generated image

[03_finish_a_generated_image.json](../examples/03_finish_a_generated_image.json) gives a clean AI render (Z-Image Turbo) deeper shadows, glowing highlights, and film texture.

![Before and after wipe of a generated woman at a cafe at dusk](images/example_generated.webp)

[Smart Grain](nodes.md#smart-grain) supplies 35mm ISO 400 grain where the render is too smooth, [Smart Tone](nodes.md#smart-tone) deepens the milky shadows, and [Smart Halation](nodes.md#smart-halation) uses `glow_color` set to `red-orange` for a faint film glow around the bright lights. Smart Color Balance is left out because a clean render has no unwanted cast, and neutralizing a dusk scene would cool down its warm lighting.

![100% crop of the face comparing the raw render with Photo Finish](images/generated_crop.jpg)

### 04 Straighten a phone photo of a framed print

[04_straighten_a_phone_photo_of_a_framed_print.json](../examples/04_straighten_a_phone_photo_of_a_framed_print.json) flattens a print photographed behind glass at an angle. Drag the four corner handles in [Perspective Correct](nodes.md#perspective-correct) onto the visible edges of the print.

![Perspective Correct editor straightening an angled phone photo of a framed print](images/corner_pin.webp)

![Angled phone photo of a framed pilot portrait beside the straightened and finished print](images/example_framed.jpg)

With `aspect_ratio` on auto, Perspective Correct estimates the print proportions from the perspective geometry and snaps to a standard `3.5x5` ratio. Smart Color Balance removes the warm tint from the glass and room light, and Smart Tone clears most of the glare haze.

The corners stay manual here: `corners_mode`'s auto modes need a flat background around the print, and the wooden frame and wall aren't one.

### 08 Keep the original faces in any restoration

[08_keep_the_original_faces_in_any_restoration.json](../examples/08_keep_the_original_faces_in_any_restoration.json) needs no diffusion or vision models, though [Face Identity Check](nodes.md#face-identity-check) and [Color Only](nodes.md#color-only) (`remove_damage` enabled) download FaceNet (~110 MB) and YuNet on first run. Pair an original scan with a restored or colorized output from any tool. The sample uses the Fibo 2 result from [example 02](#02-restore-and-colorize-a-cabinet-card).

![Close-up of the boy's face from the 1903 cabinet card: original scan, Fibo 2 restoration at 0.94, and Color Only result at 0.98](images/any_restoration.jpg)

Color Only keeps the restoration's color, broad light and shade, and cleaned-up dust or scratches while pulling faces, hair, and fine texture back from the full-resolution scan. Face Identity Check scores both images side by side. Here, Fibo 2 scores `0.94` to `0.97` across the three faces, yet it smoothed the skin and redrew the eyes and brows. Color Only brings the original features back and raises the scores to `0.97` to `0.98`. Lower `detail_size` if too much paper texture returns in plain backgrounds.

Color Only recovers fine detail, while broader face shape and proportions still come from the base restoration. If a face still scores low after Color Only, rerun the base restoration.

To try this on your own photos, crop the scan in **Perspective Correct** to match your restoration's framing (or click **Reset** if you restored the full scan). Beyond that, Color Only handles scaling, stretching, and center crops automatically and warns in its report if the two images don't line up.

### 10 Restore the color of a faded color photo

[10_restore_the_color_of_a_faded_color_photo.json](../examples/10_restore_the_color_of_a_faded_color_photo.json) recovers a 1974 color slide whose dyes faded unevenly into red and magenta, leaving milky blacks and dull whites.

![The 1974 slide of a child laying pennies on a railroad track: the faded scan, the default white balance mode, and the faded color print mode](images/faded_color.jpg)

Standard `white balance` applies one correction across all tones, so on an unevenly faded photo it leaves yellow in the platform and lavender in the sky. [Smart Color Balance](nodes.md#smart-color-balance) in `faded color print` mode aligns each channel's black and white endpoints before white-balancing, removing casts that shift between shadows and highlights. [Smart Tone](nodes.md#smart-tone) and [Smart Saturation](nodes.md#smart-saturation) then restore contrast and color.

Use `faded color print` for prints and slides that have turned red, magenta, or yellow. Keep `white balance` for scenes whose colors are meant to be strong, like a sunset, because faded mode treats channel imbalances as dye fade.

## AI restoration and outpainting

These five workflows use Fibo 2 Dev, its text encoder, and `flux2-vae` from [Comfy-Org/Fibo-2.0](https://huggingface.co/Comfy-Org/Fibo-2.0), plus Qwen3.5 9B from [Comfy-Org/MOSS-Image](https://huggingface.co/Comfy-Org/MOSS-Image) (or Claude via the Anthropic API). ComfyUI's missing-models dialog and the workflow notes link straight to each file.

### 02 Restore and colorize a cabinet card

In [02_restore_and_colorize_a_cabinet_card.json](../examples/02_restore_and_colorize_a_cabinet_card.json), [Perspective Correct](nodes.md#perspective-correct) crops a 1903 cabinet card off its mount, [Fibo Edit Prompt](nodes.md#fibo-edit-prompt) writes a structured prompt, and Fibo 2 (accelerated by [Fibo Fast Sampling](nodes.md#fibo-fast-sampling)) restores and colorizes the portrait at up to 3.3 MP. The Smart nodes finish the image, and [Face Identity Check](nodes.md#face-identity-check) scores each face against the scan.

![Before and after wipe of a faded 1903 cabinet card of a mother and two children](images/example_card.webp)

<details>
<summary>Workflow graph</summary>

![Cabinet card restoration workflow in ComfyUI](images/workflow_restore.png)

</details>

On its own, Fibo 2 redraws the entire photo, faces included. **Use Color Only** is enabled by default so [Color Only](nodes.md#color-only) keeps exact facial features from the scan while taking color, shading, and dust/scratch repairs from Fibo. Turn **Use Color Only** off if you'd rather finish Fibo's redraw directly. Either way, the workflow saves Fibo's raw output alongside the finished image.

The example's corners were placed by hand. For your own cabinet cards, set Perspective Correct's `corners_mode` to `auto: photo inside mount`: it finds the card on the scanner lid, then the photo on the card, and on this scan lands within about 20 pixels of the saved corners, under half a percent of the scan's width or height.

![Comparison of two faces from the cabinet card across the scan, Fibo 2 output, and Color Only output](images/color_only.jpg)

<img src="images/face_check.jpg" width="480" alt="Finished cabinet card with Face Identity Check boxes and similarity scores">

### 06 Restore a damaged family photo

[06_restore_a_damaged_family_photo.json](../examples/06_restore_a_damaged_family_photo.json) produced the hero image in the [README](../README.md). It takes a badly flaked 1907 family portrait through the complete scan-to-web restoration pipeline: [Fibo Edit Prompt](nodes.md#fibo-edit-prompt) writes the edit prompt (here with Claude), Fibo 2 Dev repairs and colorizes the print, [Color Only](nodes.md#color-only) keeps original faces and fine texture everywhere the paper is intact, and [QA Gate](nodes.md#qa-gate) holds the final image and web files until you approve.

Use **Known facts** to clarify details that the prompt writer might misread:

- Count the people and describe where they are.
- Identify objects and say who holds them and how.
- Include hair, eye, or clothing colors only when you know them.
- Give the year or an approximate date, such as "circa 1907", when known. It helps the model interpret clothing, hairstyles, and objects from that period.

For example:

> Two children are eating popsicles. The child on the left holds a popsicle near their mouth. The child on the right holds one down by their side.

Save people's names for the web caption.

![Four-panel comparison of the father's face: flaked scan, red damage mask, Fibo 2 repair, and final blend](images/family_damage.jpg)

Color Only detects damage across roughly a third of the scan and pulls Fibo's repair only in those regions. The young woman seated in front lost most of her face to flaking, so Color Only takes her entire face from Fibo and notes that in its report. QA Gate flags her similarity score at `0.34` so you know to inspect her face closely before approving.

> [!TIP]
> If Color Only gets a region wrong, correct just that region. Open the mask editor on the scan's Load Image node, paint over the region, and connect the node's `MASK` output to Color Only's `protect_mask` to keep the scan's detail there (a face you'd rather keep than take whole), or to `repair_mask` to take Fibo's repair where the detector missed a stain or tear. For both masks, load the scan a second time. If you move Perspective Correct's corners, connect the masks through its `mask` and `mask_2` inputs and take them from its matching outputs, so they're straightened with the scan.

### 07 Restore a shoebox of photos

[07_restore_a_shoebox_of_photos.json](../examples/07_restore_a_shoebox_of_photos.json) runs [example 06](#06-restore-a-damaged-family-photo)'s pipeline across a whole folder of scans. [Load Photo From Folder](nodes.md#load-photo-from-folder) steps through one image per run and feeds any matching `.txt` sidecar file into `known_facts`. Set ComfyUI's queue batch count to the number of photos and press Run once.

[Perspective Correct](nodes.md#perspective-correct) comes right after the loader, with `corners_mode` on `auto: print`. On a flatbed scan of a loose print, it finds the print's corners and crops it off the scanner lid. A scan that's already cropped to the photo, like the four in the sample folder, has no background to find, so it passes through unchanged and the report says the corners fell back to the full frame. A print's own plain border, such as a white margin scanned edge to edge, counts as background and is cropped too; set `corners_mode` to `manual` to keep it. For cabinet cards, set it to `auto: photo inside mount`.

![Four scans from the shoebox folder above their results: three auto-approved at 0.96+ and the Wallin family held for review at 0.53](images/shoebox.jpg)

Instead of stopping on every photo, [QA Gate](nodes.md#qa-gate) auto-approves any result where every face is judged and scores `0.80` or higher (with none missing, added, or too small to judge) and saves the finished image and web files. Photos below that threshold, as well as photos with no detectable faces, are held back and routed through [Run If](nodes.md#run-if) into a separate review file while the batch keeps moving. In the sample folder, three portraits pass automatically at `0.96` or better, while the flaked Wallin family scan is set aside for review with one face at `0.53`. Approve held photos afterwards with [example 12](#12-approve-held-photos-from-a-batch), which doesn't sample them again.

The loader's `only` is set to `not finished`, so a stopped or extended batch resumes where it left off: set `index` to 0 and queue the whole count again, and photos already saved or held are skipped without sampling them again.

### 09 Restore a damaged photo without colorizing it

[09_restore_a_damaged_photo_without_colorizing_it.json](../examples/09_restore_a_damaged_photo_without_colorizing_it.json) repairs the same flaked 1907 family portrait as [example 06](#06-restore-a-damaged-family-photo) while keeping it black and white.

- Set `output` to `black and white` in [Fibo Edit Prompt](nodes.md#fibo-edit-prompt) so the caption describes garments and surfaces in grayscale tones and asks Fibo to preserve each tone's brightness.
- Set `color` to `none (black and white)` in [Color Only](nodes.md#color-only) so the final output stays neutral gray with intact scan detail preserved. To keep a sepia or toned print's tint instead, choose `print tone (from the original)`. This example already leaves out Smart Color Balance and Smart Saturation, which would undo it.

![The father's face from the 1907 portrait: the flaked scan, Fibo 2's black-and-white repair, and the final result](images/black_and_white.jpg)

Colorizing first and converting to gray afterward changes the tones. A mid-gray dress painted dark purple turns nearly black when desaturated. Restoring in black and white preserves the scan's tonal balance. To apply this in example 02 or 06, set the same two inputs, keep colors out of `known_facts`, and replace `monochrome, sepia` with `color tint, sepia` in the negative prompt.

### 11 Extend a tightly cropped photo

[11_extend_a_tightly_cropped_photo.json](../examples/11_extend_a_tightly_cropped_photo.json) restores a tightly framed 1917 studio portrait and outpaints all four sides. It adds **Pad Image for Outpainting** to [example 06](#06-restore-a-damaged-family-photo)'s pipeline, which surrounds the scan with a flat gray band. [Fibo Edit Prompt](nodes.md#fibo-edit-prompt) detects the band, describes the photo without it, and tells Fibo to extend the scene into the margins.

![The 1917 portrait padded on all four sides, the extended result, and a close-up of her cap at the top edge before and after](images/extend.jpg)

**Use Color Only** is on, so her face and the costume keep the scan's own detail. The scan's grain and paper texture would stop at the original edge and leave a visible seam against the clean new margins, so Color Only fades that texture out over its `edge_transition` (3% of the short side) as it nears each padded side. If a face sits right at the edge, it keeps the scan's detail up to the edge. If a seam still shows, raise `edge_transition`. Three settings guide the extension in **Fibo Edit Prompt**:

- `subject_detail` is set to `portrait` so the writer describes the costume even though the figure is small in the frame.
- `known_facts` identifies the painted sky and sea, places the horizon at knee height, and gives the costume's red, white, and blue palette.
- `instruction` specifies what to continue past each edge: sky above the cap, clouds and sea at both sides, and the post and water below the shoes.

Simple backgrounds like sky, sea, or plain studio backdrops extend most reliably. Below seated subjects, Fibo may have to invent legs and furniture. Inspect every new edge by eye because QA Gate checks only faces.

## Review, animate, and publish

### 05 Approve, animate and publish a restored photo

[05_approve_animate_and_publish.json](../examples/05_approve_animate_and_publish.json) animates the restored 1903 portrait from example 02 using nodes from my [MiniMax H3 Pro](https://github.com/bardisty/comfyui-minimax-h3-pro) pack (v0.7.0 or later, which adds the **Fast Sampling** node this workflow uses on both video passes). The restored portrait is already included in `examples/media/`, so you don't need Fibo 2 for this workflow; links to the MiniMax H3 models are inside the workflow notes.

![Animated clip of the restored 1903 portrait of a mother and her two children](images/example_animate.webp)

Because video rendering and upscaling take time, the workflow pauses twice for review:

1. **[QA Gate](nodes.md#qa-gate) (photo review).** Click any face score to inspect that face up close with the before-and-after divider, then click **Full photo** to return to the group and **Approve & continue** to start the 5-second, 768p first pass.
2. **[QA Video Gate](nodes.md#qa-video-gate) (video review).** Watch the 768p clip with audio. From there, approve it to run the hi-res pass, click **New seed & run** for another take, or toggle the hi-res branch off with [Run If](nodes.md#run-if).

![Selecting the mother's score of 0.97 in QA Gate, comparing her face before and after restoration, and returning to the family portrait](images/qa_gate.webp)

At the end, [Web Export](nodes.md#web-export) writes matched before/after stills, a streamable MP4, a poster frame, and a JSON manifest that records QA Gate's face scores and how you approved the photo.

### 12 Approve held photos from a batch

[12_approve_held_photos_from_a_batch.json](../examples/12_approve_held_photos_from_a_batch.json) is the review pass for [example 07](#07-restore-a-shoebox-of-photos). [Load Photo From Folder](nodes.md#load-photo-from-folder) runs with `only` set to `held for review`: it loads each photo QA Gate held back, along with its newest `_2_review` take, and skips the rest. The take goes straight into [QA Gate](nodes.md#qa-gate), so nothing is sampled again; QA Gate still loads its face models to score the faces. The scan goes through the same [Perspective Correct](nodes.md#perspective-correct) as in example 07, so it lines up with the take: if you changed `corners_mode` there, change it here too. Takes held by a version of example 07 without Perspective Correct weren't cropped, so set `corners_mode` to `manual` to approve those.

![The flaked Wallin family scan beside its held take, approved in the review pass](../examples/12_approve_held_photos_from_a_batch.jpg)

Press Run once per photo. A photo that wasn't held is skipped at once, with the reason in the loader's report. On a held photo, click the face scores to compare each face with the scan, then **Approve & continue** to save `_2_after` and the web files, or **Load image…** to pass on another take. A loaded image counts for that photo only: on the next photo, QA Gate sets it aside and checks the held take. Approving or loading saves the photo at once. To choose again, first delete the photo's `_2_after` file. Then click **Load image…** with the take you want while the panel still shows that photo, which runs that photo again; or, to go back to the held take, click **clear** beside the loaded image, set `index` back to the photo and run it. Running the photo again without one of these passes the same choice, because QA Gate remembers it. Once a photo has `_2_after`, both this pass and example 07 skip it.
