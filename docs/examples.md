# Examples

[Photo Finish](../README.md)&emsp;[Installation](../README.md#installation)&emsp;[Running the examples](#running-the-examples)&emsp;[Node reference](nodes.md)

## Workflow gallery

Pick a photo to open its walkthrough. For a first run, try [the faded slide](#01-restore-the-color-of-a-faded-color-photo). It needs no models or API key.

| Finish a photo | Restore with Fibo 2 | Batch and publish |
| :---: | :---: | :---: |
| [<img src="../example_workflows/01_restore_the_color_of_a_faded_color_photo.jpg" height="138" alt=""><br>**01 Faded slide**](#01-restore-the-color-of-a-faded-color-photo) | [<img src="../example_workflows/02_restore_and_colorize_a_cabinet_card.jpg" height="138" alt=""><br>**02 Cabinet card**](#02-restore-and-colorize-a-cabinet-card) | [<img src="../example_workflows/05_approve_animate_and_publish.jpg" height="138" alt=""><br>**05 Photo to video**](#05-approve-animate-and-publish-a-restored-photo) |
| [<img src="../example_workflows/03_finish_a_generated_image.jpg" height="138" alt=""><br>**03 Generated image**](#03-finish-a-generated-image) | [<img src="../example_workflows/06_restore_a_damaged_family_photo.jpg" height="138" alt=""><br>**06 Damaged portrait**](#06-restore-a-damaged-family-photo) | [<img src="../example_workflows/07_restore_a_shoebox_of_photos.jpg" height="138" alt=""><br>**07 Shoebox batch**](#07-restore-a-shoebox-of-photos) |
| [<img src="../example_workflows/04_straighten_a_phone_photo_of_a_framed_print.jpg" height="138" alt=""><br>**04 Framed print**](#04-straighten-a-phone-photo-of-a-framed-print) | [<img src="../example_workflows/09_restore_a_damaged_photo_without_colorizing_it.jpg" height="138" alt=""><br>**09 Black and white**](#09-restore-a-damaged-photo-without-colorizing-it) | [<img src="../example_workflows/07b_check_batch_status.jpg" height="138" alt=""><br>**07b Batch status**](#07b-check-batch-status) |
| [<img src="../example_workflows/08_keep_the_original_faces_in_any_restoration.jpg" height="138" alt=""><br>**08 Original faces**](#08-keep-the-original-faces-in-any-restoration) | [<img src="../example_workflows/11_extend_a_tightly_cropped_photo.jpg" height="138" alt=""><br>**11 Outpainting**](#11-extend-a-tightly-cropped-photo) | [<img src="../example_workflows/10_approve_held_photos_from_a_batch.jpg" height="138" alt=""><br>**10 Held photos**](#10-approve-held-photos-from-a-batch) |

## Running the examples

1. **Open the workflow.** Look under `photo-finish` in ComfyUI's template browser (`comfyui-photo-finish` for a manual clone). You can also open **Workflow JSON**, download the raw file and drag it onto the canvas.
2. **Let it copy the samples.** As it opens, the example copies its [sample photos](../example_workflows/media/) into `ComfyUI/input/`, so **Load Image** shows the photo right away. Examples 07, 07b and 10 copy the four shoebox scans and their matching `.txt` files into `ComfyUI/input/photo_finish_examples/shoebox/`. A file that's already there is left as it is.
3. **Check the Start here group.** It walks you through the first run and lists any models you need. Click an empty area of the canvas and open the properties panel at the top right. Its **Parameters** tab lists the favorited inputs: the main settings and editable web captions.
4. **Load your own photo.** Pick it in **Load Image**. `photo_name` in [Output Names](nodes.md#output-names) changes to match the file, unless you've typed a name of your own. If the known facts, web caption, crop corners or edit instruction still describe the sample, a message offers to clear them. **Clear them** can be undone with Ctrl+Z. Workflows you saved from an older version don't have the message, so open the example again to get it.

The times in this guide are approximate. Each example uses its own settings, which can differ from the [node defaults](nodes.md).

> [!TIP]
> Examples 01–04 and 08 compare before and after in a **Compare** node. Its slider needs **Settings → Comfy → Nodes 2.0 → Modern Node Design**, and the classic canvas shows a placeholder instead. You can still see the result in the adjacent **Save Image** node. **QA Gate**'s slider works on both canvases.

## No diffusion or vision models

Examples 01, 03, 04 and 07b run without model downloads. Example 08 uses a pair of existing images and downloads small [face models](nodes.md#face-model-downloads) on first use.

### 01 Restore the color of a faded color photo

[Workflow JSON](../example_workflows/01_restore_the_color_of_a_faded_color_photo.json)&emsp;[Sample photo](../example_workflows/media/albuquerque_pennies_1974.jpg)&emsp;[Gallery](#workflow-gallery)

**A few seconds** on RTX 5080 &emsp; No models

The dyes in this 1974 slide faded unevenly, leaving red and magenta casts, milky blacks and dull whites. Compare the platform and sky across all three versions.

![The 1974 slide of a child laying pennies on a railroad track with the original scan, white balance and faded color print mode](images/faded_color.jpg)

Standard `white balance` applies one correction across all tones. Here it leaves yellow in the platform and lavender in the sky. [Smart Color Balance](nodes.md#smart-color-balance) in `faded color print` mode aligns each channel's black and white endpoints before white balancing. [Smart Tone](nodes.md#smart-tone) and [Smart Saturation](nodes.md#smart-saturation) restore contrast and color.

**For your own slide**, replace the scan in **Load Image**. `photo_name` in **Output Names** follows the file. It names the result's folder in `ComfyUI/output/photo_finish_examples/`, which is `albuquerque-pennies-1974/` for the sample. Use `faded color print` for dyes that have turned red, magenta or yellow. Choose `white balance` for a lighting cast. Strong intentional colors, such as a sunset, can look like dye fade to the first mode.

**For a black-and-white or sepia print**, set Smart Color Balance to `white balance`, or bypass it to keep the warm tone. Smart Saturation leaves nearly monochrome prints alone, and Smart Grain adds little or nothing when the scan already has texture.

### 03 Finish a generated image

[Workflow JSON](../example_workflows/03_finish_a_generated_image.json)&emsp;[Sample photo](../example_workflows/media/generated_cafe_at_dusk.jpg)&emsp;[Gallery](#workflow-gallery)

**A few seconds** on RTX 5080 &emsp; No models

Look at the headlights and string lights in this Z-Image Turbo render. [Smart Halation](nodes.md#smart-halation) adds a faint film glow with `glow_color` set to `red-orange`. [Smart Tone](nodes.md#smart-tone) deepens the milky shadows.

![A generated café scene at dusk before and after finishing](images/example_generated.webp)

At 100% you can see where [Smart Grain](nodes.md#smart-grain) adds 35mm ISO 400 texture to smooth skin and shadows.

![Full-size crop of the face comparing the raw render with Photo Finish](images/generated_crop.jpg)

**For your own render**, load it in **Load Image** and adjust the grain at full size. Leave Smart Color Balance out when the lighting is intentional. Neutralizing this scene would cool the warm light of dusk.

### 04 Straighten a phone photo of a framed print

[Workflow JSON](../example_workflows/04_straighten_a_phone_photo_of_a_framed_print.json)&emsp;[Sample photo](../example_workflows/media/framed_pilot_portrait.jpg)&emsp;[Gallery](#workflow-gallery)

**A few seconds** on RTX 5080 &emsp; No models

Place the four handles in [Perspective Correct](nodes.md#perspective-correct) on the corners of the picture, just inside the frame's shadow.

<p align="center">
  <img src="images/corner_pin.webp" width="720" alt="Dragging four corner handles around the visible print behind glass">
</p>

With `aspect_ratio` on `auto (recover from perspective)`, the node estimates the print's proportions and snaps to `3.5x5`. Smart Color Balance removes the warm tint from the glass and room light. Smart Tone clears most of the glare haze.

![The angled phone photo beside the straightened and finished pilot portrait](images/example_framed.jpg)

**For your own framed photo**, clear the sample's corners when the message offers it, keep `corners_mode` on `manual` and drag the handles onto your print. Automatic detection needs a flat background around the print. A wooden frame against a wall breaks up that background.

### 07b Check batch status

[Workflow JSON](../example_workflows/07b_check_batch_status.json)&emsp;[Shoebox folder](../example_workflows/media/shoebox/)&emsp;[Gallery](#workflow-gallery)

**No models required.** Use this workflow before, during or after a batch. It leaves saved results and the review queue untouched.

1. Open **07b Check batch status** in a separate tab. It uses the four scans from [Example 07](#07-restore-a-shoebox-of-photos). For your own album, set `folder` to the input scans and `output_folder` to the batch output folder you chose in Example 07.
2. Set the batch count to `1` and press **Run**. [Batch Status](nodes.md#batch-status) shows the totals and one line per scan, with its loader index in brackets. If you haven't restored any samples yet, all four will be **unprocessed**.
3. Press **Queue folder** in Example 07 for unprocessed scans and photos marked for retake, or open [Example 10](#10-approve-held-photos-from-a-batch) for photos awaiting review. Check the folder settings if a source is mismatched or unverified. Press **Run** in 07b to refresh the report.

### 08 Keep the original faces in any restoration

[Workflow JSON](../example_workflows/08_keep_the_original_faces_in_any_restoration.json)&emsp;[Scan](../example_workflows/media/mother_and_children_1903.jpg) and [restoration](../example_workflows/media/mother_and_children_1903_restored.jpg)&emsp;[Gallery](#workflow-gallery)

**8 s** on RTX 5080 &emsp; [Face models](nodes.md#face-model-downloads) only

Use the scan and the Fibo 2 result from [example 02](#02-restore-and-colorize-a-cabinet-card). Both files are included. Run with `remove_damage` enabled and compare the two [Face Identity Check](nodes.md#face-identity-check) outputs at full size.

![The boy's face in the scan, Fibo 2 restoration at 0.94 and Color Only result at 0.98](images/any_restoration.jpg)

Fibo 2 scored `0.94` to `0.97` across the three faces, yet smoothed the skin and redrew the eyes and brows. [Color Only](nodes.md#color-only) restores the scan's fine detail in the faces, hair and paper while keeping the restoration's color, broad shading and repairs to dust and scratches. Scores rise to `0.97` to `0.98`. White in the damage mask shows where repairs replaced scan detail.

**For your own restoration**, pair a full-resolution scan with the result from any tool.

- Crop the scan in **Perspective Correct** to match the restoration, or click **Reset** for a full scan. Color Only handles scaling, stretching and center crops automatically. Check its report for alignment warnings.
- Lower `detail_size` if plain backgrounds pick up too much paper texture.
- If a face still scores low, rerun the base restoration. It supplies the broader face shape and proportions.

## AI restoration and outpainting

Use ComfyUI's missing-models dialog or the links in each workflow's notes to get [Fibo 2 Dev, its text encoder and `flux2-vae`](https://huggingface.co/Comfy-Org/Fibo-2.0). [Face detection and scoring](nodes.md#face-model-downloads) download YuNet and FaceNet (about 110 MB for FaceNet) on first use.

| Prompt writer | Setup |
| --- | --- |
| Local, the default | Download [Qwen3.5 9B](https://huggingface.co/Comfy-Org/MOSS-Image). No API key is needed. [Example 11](#11-extend-a-tightly-cropped-photo) shows this setup. |
| Claude, used for most other Fibo results here | [Set up an API key](nodes.md#claude-api-key-setup) and set `provider` to `claude`. The node sends a resized copy of your photo and the prompt to the Anthropic API and may incur charges. The **Vision model** loader is then bypassed, so ComfyUI doesn't ask for the 7.3 GB Qwen3.5 9B download. In a workflow saved with `claude`, bypass it yourself: select it and press Ctrl+B. |

**If Fibo invents people, objects or texture**, lower **Change: Fibo's max megapixels** from `3.3` to about `2`, change the sampler's seed or add to **Known facts**. A smaller canvas also renders faster. With **Use Color Only** on, the finished photo keeps the scan's full size, so only the color, shading and repairs come from the smaller render. With it off, the finished photo is the size Fibo rendered.

### 02 Restore and colorize a cabinet card

[Workflow JSON](../example_workflows/02_restore_and_colorize_a_cabinet_card.json)&emsp;[Sample photo](../example_workflows/media/mother_and_children_1903.jpg)&emsp;[Gallery](#workflow-gallery)

**3 min** on RTX 5080 &emsp; [Fibo 2, prompt writer and face models](#ai-restoration-and-outpainting)

Use the preset crop just inside the mount and check **Known facts** before running. [Perspective Correct](nodes.md#perspective-correct) crops the 1903 cabinet card. [Fibo Edit Prompt](nodes.md#fibo-edit-prompt) writes the structured prompt, and [Fibo Fast Sampling](nodes.md#fibo-fast-sampling) accelerates the 50-step restoration at up to 3.3 MP.

<p align="center">
  <img src="images/example_card.webp" width="440" alt="A faded 1903 cabinet card of a mother and her two children before and after colorization">
</p>

Fibo 2 redraws faces along with the rest of the photo. **Use Color Only** is on by default. Compare the eyes and eyebrows below. [Color Only](nodes.md#color-only) keeps the scan's features and takes color, shading and dust or scratch repairs from Fibo.

![Two faces from the cabinet card across the original scan, Fibo 2 output and Color Only output](images/color_only.jpg)

Turn **Use Color Only** off to finish Fibo's redraw directly. Either way, the Smart nodes finish the photo and [Face Identity Check](nodes.md#face-identity-check) scores each face against the scan. Look in `ComfyUI/output/photo_finish_examples/mother-and-children-1903/` for the cropped scan, raw Fibo output and finished image.

<p align="center">
  <img src="images/face_check.jpg" width="560" alt="Finished cabinet card with Face Identity Check boxes and similarity scores">
</p>

**For your own cabinet card**, try `corners_mode` set to `auto: photo inside mount`. It finds the card on the scanner lid, then the photo on the card. If one corner is a little off, press **Use these corners** and drag it. On this scan it lands within about 20 pixels of the hand-placed corners, under half a percent of the scan's width or height.

![Full cabinet card workflow from Load Image through restoration, finishing and face scoring](images/workflow_restore.png)

### 06 Restore a damaged family photo

[Workflow JSON](../example_workflows/06_restore_a_damaged_family_photo.json)&emsp;[Sample photo](../example_workflows/media/shoebox/wallin_family_1907.jpg)&emsp;[Gallery](#workflow-gallery)

**3 min** on RTX 5080 &emsp; [Fibo 2, prompt writer and face models](#ai-restoration-and-outpainting)

Keep the full 1907 Wallin family scan. [Fibo Edit Prompt](nodes.md#fibo-edit-prompt) used Claude for this result. Fibo 2 Dev repaired and colorized the print. [QA Gate](nodes.md#qa-gate) waits for **Approve & continue** before saving the finished photo and web files.

<p align="center">
  <img src="images/hero.webp" width="560" alt="The Wallin family portrait before and after repairing the flaked paper and colorizing the scan">
</p>

[Color Only](nodes.md#color-only) detected damage across roughly a third of the scan. On the father's face, the red mask marks where it used Fibo's repairs. The intact areas keep the scan's fine texture.

![The father's face in the flaked scan, red damage mask, Fibo 2 repair and final blend](images/family_damage.jpg)

Most of the seated young woman's face had flaked away. Color Only used Fibo's entire reconstruction there. She's face 6 in the [QA Gate screenshots](nodes.md#inspect-reconstructed-faces). Click the dashed box or **Reconstructed** button to inspect her face. Even a green score can appear beside that label. The score measures resemblance, while the label tells you where the detail came from.

**For your own portrait**, use **Known facts** to count and place the people. Describe objects, who holds them and how. A date such as “circa 1907” helps the model interpret clothing, hairstyles and objects. Include hair, eye and clothing colors only if you know them. Save names for the web caption.

> Two children are eating popsicles. The child on the left holds a popsicle near their mouth. The child on the right holds one down by their side.

**To go back to an earlier take**, press **Load image…** in QA Gate. Each time the gate stops, the workflow saves the take as `_2_review` in the photo's folder, so a take you replaced with **New seed & run** is still there after a restart.

<details>
<summary>Correct a missed tear or protect a face, without running Fibo again</summary>

1. Run the workflow once. It saves the cropped scan as `_1_before` in the photo's folder in `ComfyUI/output/photo_finish_examples/`.
2. Add a second **Load Image** node. Click **choose file to upload** and pick that `_1_before` PNG.
3. Open the mask editor on the new node and paint the area.
4. Connect its `MASK` straight to Color Only's `repair_mask` to take Fibo's repair where the detector missed a stain or tear, or to `protect_mask` to keep the scan's detail. For both, add a third Load Image.
5. Press **Run**. While ComfyUI still has the restoration cached, only Color Only and the steps after it run. You can repaint as often as you like.

Leave the first Load Image alone. Painting on it changes the file that everything else starts from, so the prompt and Fibo's 3-minute restoration run again, and Claude charges for a new prompt. The same goes for a mask that passes through Perspective Correct.

</details>

### 07 Restore a shoebox of photos

[Workflow JSON](../example_workflows/07_restore_a_shoebox_of_photos.json)&emsp;[Shoebox folder](../example_workflows/media/shoebox/)&emsp;[Gallery](#workflow-gallery)

**3 min per photo** on RTX 5080 &emsp; [Fibo 2, prompt writer and face models](#ai-restoration-and-outpainting)

1. Opening the example copies the four scans and their notes to `ComfyUI/input/photo_finish_examples/shoebox/`. Press **Queue folder** on Load Photo From Folder to queue one run per photo. For your own batch, put the scans in a folder inside `ComfyUI/input/` and set `folder` to its name.
2. [Load Photo From Folder](nodes.md#load-photo-from-folder) runs the [family photo workflow](#06-restore-a-damaged-family-photo) once per scan. Each matching `.txt` file supplies `known_facts`. For facts that hold for the whole album, such as the place and the period, add a `_folder.txt`.
3. [QA Gate](nodes.md#qa-gate) saves the finished photo and web files if it can judge every face and all score at least `0.80`. A missing, added, tiny or low-scoring face holds the photo for review. So does a photo with no detectable faces. [Run If](nodes.md#run-if) saves a separate review copy and the batch continues.

![Four scans above their results. Three passed at 0.96 or higher and the Wallin family was held for one face at 0.53.](images/shoebox.jpg)

In this run, three portraits passed at `0.96` or better. One face in the Wallin family scored `0.53`. Open [example 10](#10-approve-held-photos-from-a-batch) to review the saved take without sampling again.

To review every whole-face repair, turn on **hold_reconstructed_faces** in the Parameters panel. Leave **Use Color Only** and **remove_damage** on so the gate can check for reconstructions. The option is off by default.

**For your own folder**, set **Change: batch output folder** once for both the loader and [Output Names](nodes.md#output-names). The button counts the photos for you, however many there are.

**Check the crops first.** QA Gate compares each result with its own crop, so it can't tell when a crop cut someone off.

1. Click **The scan** preview to select it, and set the batch count to the number of photos.
2. Press the blue play button above the node. Only the loader, the crop and the preview run, in a second or two per photo, and nothing is saved in the batch folder.
3. Look through the crops in ComfyUI's job list. It keeps the last 64 jobs by default, so check a big folder in parts.
4. Set the batch count back to `1`, then press **Queue folder**. It doesn't matter where `index` ended up.

**To check progress**, open [Example 07b](#07b-check-batch-status) in a separate tab and give it the same two folders. Press **Run** to see which photos need restoration or review.

Keep a separate output folder for each album. If two albums both contain `001.png`, the loader can detect a different scan from the fingerprint saved with new results. For a **source mismatch**, check both folder settings before resuming. Older results without a fingerprint still use the filename.

**To resume a batch**, leave `only` on `not finished` and press **Queue folder** again. It checks the saved files, queues the photos that still need a run, and tells you how many are finished or waiting for review. If the newest held take is damaged, the loader names it in the report and the workflow generates a new take. The damaged file stays in place.

**To change the finish of the whole batch**, adjust the finishing nodes, set `only` to `every photo` and press **Queue folder**. [Reuse Restoration](nodes.md#reuse-restoration) loads each photo's saved Fibo result, so a photo takes seconds instead of minutes. Fibo runs again only for photos whose crop, notes, Fibo settings or seed changed, and for batches made with an older copy of this example. Each photo gets a new `_2_after` and new web files, or a new held take. If QA Gate holds a photo that was already finished, the finished one stays until you choose in [Example 10](#10-approve-held-photos-from-a-batch). Set `only` back to `not finished` afterwards.

**To restore a photo again**, choose **Mark for retake** when it comes up in [Example 10](#10-approve-held-photos-from-a-batch). The next **Queue folder** runs it with a new seed, and the photo keeps that seed when you change the finish later. The old take stays on disk.

Open a fresh copy of Example 07 to get the updated save order. Web Export now finishes before Save Image writes `_2_after`. If an older workflow saved `_2_after` without the web files, move that photo's `_2_after` files to a backup folder. Approve its held take in [Example 10](#10-approve-held-photos-from-a-batch) if it has one, or resume Example 07 to restore it again.

| What you scanned | [Perspective Correct](nodes.md#perspective-correct) after the loader |
| --- | --- |
| Loose print on a flatbed | Keep `auto: print` to crop away the scanner lid. |
| Already cropped photos, like the four samples | With no background to detect, the node reports that it used the full frame. |
| Print with a plain margin you want to keep | Use `manual`. Automatic detection can treat a white border as background even on an edge-to-edge scan. |
| Mounted cabinet card | Choose `auto: photo inside mount`. |

### 09 Restore a damaged photo without colorizing it

[Workflow JSON](../example_workflows/09_restore_a_damaged_photo_without_colorizing_it.json)&emsp;[Sample photo](../example_workflows/media/shoebox/wallin_family_1907.jpg)&emsp;[Gallery](#workflow-gallery)

**3 min** on RTX 5080 &emsp; [Fibo 2, prompt writer and face models](#ai-restoration-and-outpainting)

Compare this repair with the color version in [example 06](#06-restore-a-damaged-family-photo). Repairing directly in grayscale preserves the scan's tonal balance. If a colorizer paints a mid-gray dress dark purple, converting the result back to gray can leave the dress nearly black.

![The father's face in the flaked scan, Fibo 2 black-and-white repair and finished blend](images/black_and_white.jpg)

| Node | Setting | Effect |
| --- | --- | --- |
| [Fibo Edit Prompt](nodes.md#fibo-edit-prompt) | `output` → `black and white` | Describes garments and surfaces in grayscale and asks Fibo to preserve their brightness. |
| [Color Only](nodes.md#color-only) | `color` → `none (black and white)` | Keeps repaired areas and intact scan detail in neutral gray. |
| Color Only for sepia prints | `color` → `print tone (from the original)` | Preserves the print's tint. This workflow leaves out Smart Color Balance and Smart Saturation, which would change it. |

**For your own print**, use the same pair of settings in example 02 or 06. Leave colors out of `known_facts` and replace `monochrome, sepia` with `color tint, sepia` in the negative prompt.

### 11 Extend a tightly cropped photo

[Workflow JSON](../example_workflows/11_extend_a_tightly_cropped_photo.json)&emsp;[Sample photo](../example_workflows/media/francelia_billington_1917.jpg)&emsp;[Gallery](#workflow-gallery)

**3 min** on RTX 5080 &emsp; [Fibo 2, prompt writer and face models](#ai-restoration-and-outpainting)

This 1917 studio portrait uses [example 06](#06-restore-a-damaged-family-photo) with **Pad Image for Outpainting**. It adds gray padding of 256 px above, 168 px on each side and 128 px below. [Fibo Edit Prompt](nodes.md#fibo-edit-prompt) detects the padding, describes the photo inside it and tells Fibo how to continue the scene.

![The 1917 portrait padded on all four sides, the extended result and a close-up of the sky above the cap](images/extend.jpg)

| Fibo Edit Prompt input | How it guides this extension |
| --- | --- |
| `subject_detail` | `portrait` keeps the costume in the description even though the figure is small. |
| `known_facts` | Identifies the painted sky and sea, places the horizon at knee height and gives the red, white and blue palette. |
| `instruction` | Extends the sky above the cap, clouds and sea at the sides, and the post and water below the shoes. |

**Use Color Only** keeps the original face and costume detail. It fades the scan's grain and paper texture near each padded edge over `edge_transition`, set to 3% of the short side. Faces at an edge keep their detail. Raise `edge_transition` if a seam shows.

**For your own photo**, start with sky, sea or a plain studio backdrop. Below seated subjects, Fibo may invent legs or furniture. Inspect every new edge by eye because QA Gate scores only faces.

## Review, animate, and publish

### 05 Approve, animate and publish a restored photo

[Workflow JSON](../example_workflows/05_approve_animate_and_publish.json)&emsp;[Scan](../example_workflows/media/mother_and_children_1903.jpg) and [restoration](../example_workflows/media/mother_and_children_1903_restored.jpg)&emsp;[Gallery](#workflow-gallery)

**9 min** on RTX 5080 &emsp; [MiniMax H3 Pro](https://github.com/bardisty/comfyui-minimax-h3-pro) 0.9.0+, H3 models and face scoring

Both the scan and the restored portrait from [example 02](#02-restore-and-colorize-a-cabinet-card) are included, so you can skip Fibo 2. The workflow notes link to the H3 models. The example needs MiniMax H3 Pro 0.9.0 or later, which renamed the hi-res preset it uses. In an older copy of this workflow, pick **Hi-res pass: Euler, 12 steps** again in **Hi-res sampling**.

<p align="center">
  <img src="images/example_animate.webp" width="480" alt="Five-second animation of the restored 1903 portrait of a mother and her two children">
</p>

1. **Review the photo in [QA Gate](nodes.md#qa-gate).** Click a face score to compare that face with the scan. Click **Full photo** to return to the group. **Approve & continue** starts a five-second, 768p video pass.
2. **Review motion and audio in [QA Video Gate](nodes.md#qa-video-gate).** Approve the clip for the optional 1.5× pass, choose **New seed & run** for another take or switch off the higher-resolution branch with [Run If](nodes.md#run-if).

<p align="center">
  <img src="images/qa_gate.webp" width="620" alt="Selecting the mother's score of 0.97, comparing her face with the scan and returning to the group">
</p>

**For your own portrait**, replace both images, then write your own animation idea and web caption. [Web Export](nodes.md#web-export) writes matched before-and-after stills, a streamable MP4, a poster and a JSON manifest with the face scores and approval record.

<a id="12-approve-held-photos-from-a-batch"></a><!-- its number until 0.5.0; the 0.4.0 release notes link here -->

### 10 Approve held photos from a batch

[Workflow JSON](../example_workflows/10_approve_held_photos_from_a_batch.json)&emsp;[Held takes from 07](#07-restore-a-shoebox-of-photos)&emsp;[Gallery](#workflow-gallery)

**Seconds per photo** on RTX 5080 &emsp; [Face models](nodes.md#face-model-downloads) only

Run [example 07](#07-restore-a-shoebox-of-photos) first. Open a fresh copy of Example 10 from the template browser for automatic crop matching and the updated save order. The [review queue](nodes.md#review-a-batch) goes straight to photos with a `_2_review` take and no readable `_2_after` image. The loader matches the newest take to the `_1_before` scan that Example 07 saved after cropping. [QA Gate](nodes.md#qa-gate) and Web Export use that same crop.

<p align="center">
  <img src="../example_workflows/10_approve_held_photos_from_a_batch.jpg" width="640" alt="The flaked Wallin family scan beside the saved restoration in the review pass">
</p>

1. Set the queue batch count back to `1` and press **Run** once. QA Gate shows the original filename, its position among the held photos and how many still need a decision.
2. Read the saved reason for review, then click a face score or **Reconstructed** button to compare the result with the scan. Older PNGs and files saved without metadata may lack the reason or repair markers. QA Gate still scores the faces again.
3. Choose **Approve & continue** to save the take or **Load image…** to save a replacement for this photo. The workflow writes the web files first, then saves `_2_after` and opens the next held photo. If either step fails, fix the error and press **Run** to review the same photo again.
4. Choose **Mark for retake** if you don't like the result. The queue leaves that photo out until **Queue folder** in Example 07 has restored it again with a new seed.
5. Choose **Skip for now** to move a photo to the back of the queue. With one photo left, this pauses review. Press **Run** to resume, even after restarting ComfyUI.
6. If you ran a finished photo again and QA Gate held the new take, the queue offers that take too. **Approve & continue** uses it. **Keep finished photo** leaves the photo as it is, and the queue won't offer that take again.

**For your own batch**, set `folder` and **Change: batch output folder** to the input and output folders from Example 07. Keep the saved `_1_before` PNGs alongside the held takes. The loader checks the pixels, so the file counters can differ.

**If QA Gate reports no verified crop**, check the alignment with the slider. Older takes, files saved without metadata and missing or edited crops use [Perspective Correct](nodes.md#perspective-correct) on the input scan. Match its settings to Example 07 and press **Run** again if needed. For batches made without cropping, use `manual` with full-frame corners.

<details>
<summary>Change a choice after saving</summary>

Move that photo's `_2_after` files to a backup folder and leave its `_2_review` files in place. Press **Run** to refresh the queue. When that photo comes up, approve the newest take or use **Load image…** to choose another one. Saving again replaces the web files.

</details>

[Back to the gallery](#workflow-gallery)&emsp;[Node reference](nodes.md)&emsp;[Photo credits](../README.md#photo-credits)
