# Examples

[Photo Finish](../README.md)&emsp;[Installation](../README.md#installation)&emsp;[Running the examples](#running-the-examples)&emsp;[Node reference](nodes.md)

## Workflow gallery

Pick a photo to open its walkthrough. For a first run, try [the wedding print](#01-finish-a-faded-print). It needs no models or API key.

| Finish a photo | Restore with Fibo 2 | Compare, batch and publish |
| :---: | :---: | :---: |
| [<img src="../examples/01_finish_a_faded_print.jpg" height="138" alt=""><br>**01 Faded print**](#01-finish-a-faded-print) | [<img src="../examples/02_restore_and_colorize_a_cabinet_card.jpg" height="138" alt=""><br>**02 Cabinet card**](#02-restore-and-colorize-a-cabinet-card) | [<img src="../examples/08_keep_the_original_faces_in_any_restoration.jpg" height="138" alt=""><br>**08 Original faces**](#08-keep-the-original-faces-in-any-restoration) |
| [<img src="../examples/10_restore_the_color_of_a_faded_color_photo.jpg" height="138" alt=""><br>**10 Faded slide**](#10-restore-the-color-of-a-faded-color-photo) | [<img src="../examples/06_restore_a_damaged_family_photo.jpg" height="138" alt=""><br>**06 Damaged portrait**](#06-restore-a-damaged-family-photo) | [<img src="../examples/05_approve_animate_and_publish.jpg" height="138" alt=""><br>**05 Photo to video**](#05-approve-animate-and-publish-a-restored-photo) |
| [<img src="../examples/03_finish_a_generated_image.jpg" height="138" alt=""><br>**03 Generated image**](#03-finish-a-generated-image) | [<img src="../examples/09_restore_a_damaged_photo_without_colorizing_it.jpg" height="138" alt=""><br>**09 Black and white**](#09-restore-a-damaged-photo-without-colorizing-it) | [<img src="../examples/07_restore_a_shoebox_of_photos.jpg" height="138" alt=""><br>**07 Shoebox batch**](#07-restore-a-shoebox-of-photos) |
| [<img src="../examples/04_straighten_a_phone_photo_of_a_framed_print.jpg" height="138" alt=""><br>**04 Framed print**](#04-straighten-a-phone-photo-of-a-framed-print) | [<img src="../examples/11_extend_a_tightly_cropped_photo.jpg" height="138" alt=""><br>**11 Outpainting**](#11-extend-a-tightly-cropped-photo) | [<img src="../examples/12_approve_held_photos_from_a_batch.jpg" height="138" alt=""><br>**12 Held photos**](#12-approve-held-photos-from-a-batch) |

## Running the examples

1. **Open the workflow.** Look under `photo-finish` in ComfyUI's template browser (`comfyui-photo-finish` for a manual clone). You can also open **Workflow JSON**, download the raw file and drag it onto the canvas.
2. **Let it copy the samples.** As it opens, the example copies its [sample photos](../examples/media/) into `ComfyUI/input/`, so **Load Image** shows the photo right away. Examples 07 and 12 copy the four shoebox scans and their matching `.txt` files into `ComfyUI/input/photo_finish_examples/shoebox/`. A file that's already there is left as it is.
3. **Check the Start here group.** It lists any models you need and explains the node colors. Click an empty area of the canvas and open the properties panel at the top right. Its **Parameters** tab lists the favorited inputs: the main settings and editable web captions.

The times in this guide are approximate. Each example uses its own settings, which can differ from the [node defaults](nodes.md).

> [!TIP]
> Examples 01–04, 08 and 10 compare before and after in a **Compare** node. Its slider needs **Settings → Comfy → Nodes 2.0 → Modern Node Design**, and the classic canvas shows a placeholder instead. You can still see the result in the adjacent **Save Image** node. **QA Gate**'s slider works on both canvases.

## No diffusion or vision models

Examples 01, 03, 04 and 10 run without model downloads. Example 08 uses a pair of existing images and downloads small [face models](nodes.md#face-model-downloads) on first use.

### 01 Finish a faded print

[Workflow JSON](../examples/01_finish_a_faded_print.json)&emsp;[Sample photo](../examples/media/wedding_party_1920s.jpg)&emsp;[Gallery](#workflow-gallery)

**20 s** on RTX 5080 &emsp; No models

Run with the defaults. Compare the suits and shoes in this yellowed 1920s wedding portrait, then check that you can still see the folds in the white dresses.

<p align="center">
  <img src="images/example_print.webp" width="440" alt="A wedding print before and after removing the yellow cast and restoring deep shadows">
</p>

Read the reports on the four Smart nodes. [Smart Color Balance](nodes.md#smart-color-balance) removes the yellow cast and [Smart Tone](nodes.md#smart-tone) brings the shadows down to black. [Smart Saturation](nodes.md#smart-saturation) leaves the nearly monochrome print alone. [Smart Grain](nodes.md#smart-grain) finds more texture than its medium-format target, so it adds none.

**For your own print**, replace the scan in **Load Image** and set `photo_name` in **Output Names**. It names the result's folder in `ComfyUI/output/photo_finish_examples/`, which is `wedding-party-1920s/` for the sample. Match the film format and ISO in Smart Grain, then check shadow detail before increasing contrast.

### 03 Finish a generated image

[Workflow JSON](../examples/03_finish_a_generated_image.json)&emsp;[Sample photo](../examples/media/generated_cafe_at_dusk.jpg)&emsp;[Gallery](#workflow-gallery)

**A few seconds** on RTX 5080 &emsp; No models

Look at the headlights and string lights in this Z-Image Turbo render. [Smart Halation](nodes.md#smart-halation) adds a faint film glow with `glow_color` set to `red-orange`. [Smart Tone](nodes.md#smart-tone) deepens the milky shadows.

![A generated café scene at dusk before and after finishing](images/example_generated.webp)

At 100% you can see where [Smart Grain](nodes.md#smart-grain) adds 35mm ISO 400 texture to smooth skin and shadows.

![Full-size crop of the face comparing the raw render with Photo Finish](images/generated_crop.jpg)

**For your own render**, set `photo_name` in **Output Names** and adjust the grain at full size. Leave Smart Color Balance out when the lighting is intentional. Neutralizing this scene would cool the warm light of dusk.

### 04 Straighten a phone photo of a framed print

[Workflow JSON](../examples/04_straighten_a_phone_photo_of_a_framed_print.json)&emsp;[Sample photo](../examples/media/framed_pilot_portrait.jpg)&emsp;[Gallery](#workflow-gallery)

**A few seconds** on RTX 5080 &emsp; No models

Place the four handles in [Perspective Correct](nodes.md#perspective-correct) on the corners of the picture, just inside the frame's shadow.

<p align="center">
  <img src="images/corner_pin.webp" width="720" alt="Dragging four corner handles around the visible print behind glass">
</p>

With `aspect_ratio` on `auto (recover from perspective)`, the node estimates the print's proportions and snaps to `3.5x5`. Smart Color Balance removes the warm tint from the glass and room light. Smart Tone clears most of the glare haze.

![The angled phone photo beside the straightened and finished pilot portrait](images/example_framed.jpg)

**For your own framed photo**, set `photo_name` in **Output Names** and keep `corners_mode` on `manual`. Automatic detection needs a flat background around the print. A wooden frame against a wall breaks up that background.

### 10 Restore the color of a faded color photo

[Workflow JSON](../examples/10_restore_the_color_of_a_faded_color_photo.json)&emsp;[Sample photo](../examples/media/albuquerque_pennies_1974.jpg)&emsp;[Gallery](#workflow-gallery)

**A few seconds** on RTX 5080 &emsp; No models

The dyes in this 1974 slide faded unevenly, leaving red and magenta casts, milky blacks and dull whites. Compare the platform and sky across all three versions.

![The 1974 slide of a child laying pennies on a railroad track with the original scan, white balance and faded color print mode](images/faded_color.jpg)

Standard `white balance` applies one correction across all tones. Here it leaves yellow in the platform and lavender in the sky. [Smart Color Balance](nodes.md#smart-color-balance) in `faded color print` mode aligns each channel's black and white endpoints before white balancing. [Smart Tone](nodes.md#smart-tone) and [Smart Saturation](nodes.md#smart-saturation) restore contrast and color.

**For your own slide**, set `photo_name` in **Output Names**. Use `faded color print` for dyes that have turned red, magenta or yellow. Choose `white balance` for a lighting cast. Strong intentional colors, such as a sunset, can look like dye fade to the first mode.

### 08 Keep the original faces in any restoration

[Workflow JSON](../examples/08_keep_the_original_faces_in_any_restoration.json)&emsp;[Scan](../examples/media/mother_and_children_1903.jpg) and [restoration](../examples/media/mother_and_children_1903_restored.jpg)&emsp;[Gallery](#workflow-gallery)

**8 s** on RTX 5080 &emsp; [Face models](nodes.md#face-model-downloads) only

Use the scan and the Fibo 2 result from [example 02](#02-restore-and-colorize-a-cabinet-card). Both files are included. Run with `remove_damage` enabled and compare the two [Face Identity Check](nodes.md#face-identity-check) outputs at full size.

![The boy's face in the scan, Fibo 2 restoration at 0.94 and Color Only result at 0.98](images/any_restoration.jpg)

Fibo 2 scored `0.94` to `0.97` across the three faces, yet smoothed the skin and redrew the eyes and brows. [Color Only](nodes.md#color-only) restores the scan's fine detail in the faces, hair and paper while keeping the restoration's color, broad shading and repairs to dust and scratches. Scores rise to `0.97` to `0.98`. White in the damage mask shows where repairs replaced scan detail.

**For your own restoration**, pair a full-resolution scan with the result from any tool, and set `photo_name` in **Output Names**.

- Crop the scan in **Perspective Correct** to match the restoration, or click **Reset** for a full scan. Color Only handles scaling, stretching and center crops automatically. Check its report for alignment warnings.
- Lower `detail_size` if plain backgrounds pick up too much paper texture.
- If a face still scores low, rerun the base restoration. It supplies the broader face shape and proportions.

## AI restoration and outpainting

Use ComfyUI's missing-models dialog or the links in each workflow's notes to get [Fibo 2 Dev, its text encoder and `flux2-vae`](https://huggingface.co/Comfy-Org/Fibo-2.0). [Face detection and scoring](nodes.md#face-model-downloads) download YuNet and FaceNet (about 110 MB for FaceNet) on first use.

| Prompt writer | Setup |
| --- | --- |
| Local, the default | Download [Qwen3.5 9B](https://huggingface.co/Comfy-Org/MOSS-Image). No API key is needed. [Example 11](#11-extend-a-tightly-cropped-photo) shows this setup. |
| Claude, used for most other Fibo results here | [Set up an API key](nodes.md#claude-api-key-setup) and set `provider` to `claude`. The node sends a resized copy of your photo and the prompt to the Anthropic API and may incur charges. Bypass the **Vision model** loader (select it and press Ctrl+B) to skip the 7.3 GB Qwen3.5 9B download: ComfyUI checks every connected loader's file before a run, even one the prompt writer won't use. |

**If Fibo invents people, objects or texture**, lower **Change: Fibo's max megapixels** from `3.3` to about `2`, change the sampler's seed or add to **Known facts**. A smaller canvas also renders faster. With **Use Color Only** on, the finished photo keeps the scan's full size, so only the color, shading and repairs come from the smaller render. With it off, the finished photo is the size Fibo rendered.

### 02 Restore and colorize a cabinet card

[Workflow JSON](../examples/02_restore_and_colorize_a_cabinet_card.json)&emsp;[Sample photo](../examples/media/mother_and_children_1903.jpg)&emsp;[Gallery](#workflow-gallery)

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

**For your own cabinet card**, try `corners_mode` set to `auto: photo inside mount`. It finds the card on the scanner lid, then the photo on the card. On this scan it lands within about 20 pixels of the hand-placed corners, under half a percent of the scan's width or height.

![Full cabinet card workflow from Load Image through restoration, finishing and face scoring](images/workflow_restore.png)

### 06 Restore a damaged family photo

[Workflow JSON](../examples/06_restore_a_damaged_family_photo.json)&emsp;[Sample photo](../examples/media/shoebox/wallin_family_1907.jpg)&emsp;[Gallery](#workflow-gallery)

**3 min** on RTX 5080 &emsp; [Fibo 2, prompt writer and face models](#ai-restoration-and-outpainting)

Keep the full 1907 Wallin family scan. [Fibo Edit Prompt](nodes.md#fibo-edit-prompt) used Claude for this result. Fibo 2 Dev repaired and colorized the print. [QA Gate](nodes.md#qa-gate) waits for **Approve & continue** before saving the finished photo and web files.

<p align="center">
  <img src="images/hero.webp" width="560" alt="The Wallin family portrait before and after repairing the flaked paper and colorizing the scan">
</p>

[Color Only](nodes.md#color-only) detected damage across roughly a third of the scan. On the father's face, the red mask marks where it used Fibo's repairs. The intact areas keep the scan's fine texture.

![The father's face in the flaked scan, red damage mask, Fibo 2 repair and final blend](images/family_damage.jpg)

Most of the seated young woman's face had flaked away. Color Only used Fibo's entire reconstruction there and counted it as a face taken whole, in the report and in the web manifest's `color_only` record. Neither says which face it was. QA Gate flagged her similarity score of `0.34`. Click the score to inspect her face before approving.

**For your own portrait**, use **Known facts** to count and place the people. Describe objects, who holds them and how. A date such as “circa 1907” helps the model interpret clothing, hairstyles and objects. Include hair, eye and clothing colors only if you know them. Save names for the web caption.

> Two children are eating popsicles. The child on the left holds a popsicle near their mouth. The child on the right holds one down by their side.

<details>
<summary>Correct a missed tear or protect a face with a mask</summary>

1. Open the mask editor on the scan's **Load Image** node and paint the area.
2. Connect `MASK` to Color Only's `protect_mask` to keep the scan's detail or `repair_mask` to take Fibo's repair where the detector missed a stain or tear. Load the scan a second time to draw both masks.
3. If you move the corners in Perspective Correct, route the masks through its `mask` and `mask_2` inputs and matching outputs so they stay aligned.

</details>

### 07 Restore a shoebox of photos

[Workflow JSON](../examples/07_restore_a_shoebox_of_photos.json)&emsp;[Shoebox folder](../examples/media/shoebox/)&emsp;[Gallery](#workflow-gallery)

**3 min per photo** on RTX 5080 &emsp; [Fibo 2, prompt writer and face models](#ai-restoration-and-outpainting)

1. Opening the example copies the four scans and their notes to `ComfyUI/input/photo_finish_examples/shoebox/`. Set the queue batch count to `4` and press **Run** once. For your own batch, put the scans in a folder inside `ComfyUI/input/` and set `folder` to its name.
2. [Load Photo From Folder](nodes.md#load-photo-from-folder) runs the [family photo workflow](#06-restore-a-damaged-family-photo) once per scan. Each matching `.txt` file supplies `known_facts`.
3. [QA Gate](nodes.md#qa-gate) saves the finished photo and web files if it can judge every face and all score at least `0.80`. A missing, added, tiny or low-scoring face holds the photo for review. So does a photo with no detectable faces. [Run If](nodes.md#run-if) saves a separate review copy and the batch continues.

![Four scans above their results. Three passed at 0.96 or higher and the Wallin family was held for one face at 0.53.](images/shoebox.jpg)

In this run, three portraits passed at `0.96` or better. One face in the Wallin family scored `0.53`. Open [example 12](#12-approve-held-photos-from-a-batch) to review the saved take without sampling again.

**For your own folder**, queue one run per photo. This workflow sets the loader's `only` filter to `not finished`. To resume a stopped batch or add new photos, reset `index` to `0` and queue the full count. The loader skips finished and held photos. **Change: batch output folder** sets where they're saved, for both the loader's check and [Output Names](nodes.md#output-names). See [cache settings](nodes.md#load-photo-from-folder) if a finished photo runs again.

| What you scanned | [Perspective Correct](nodes.md#perspective-correct) after the loader |
| --- | --- |
| Loose print on a flatbed | Keep `auto: print` to crop away the scanner lid. |
| Already cropped photos, like the four samples | With no background to detect, the node reports that it used the full frame. |
| Print with a plain margin you want to keep | Use `manual`. Automatic detection can treat a white border as background even on an edge-to-edge scan. |
| Mounted cabinet card | Choose `auto: photo inside mount`. |

### 09 Restore a damaged photo without colorizing it

[Workflow JSON](../examples/09_restore_a_damaged_photo_without_colorizing_it.json)&emsp;[Sample photo](../examples/media/shoebox/wallin_family_1907.jpg)&emsp;[Gallery](#workflow-gallery)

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

[Workflow JSON](../examples/11_extend_a_tightly_cropped_photo.json)&emsp;[Sample photo](../examples/media/francelia_billington_1917.jpg)&emsp;[Gallery](#workflow-gallery)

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

[Workflow JSON](../examples/05_approve_animate_and_publish.json)&emsp;[Scan](../examples/media/mother_and_children_1903.jpg) and [restoration](../examples/media/mother_and_children_1903_restored.jpg)&emsp;[Gallery](#workflow-gallery)

**9 min** on RTX 5080 &emsp; [MiniMax H3 Pro](https://github.com/bardisty/comfyui-minimax-h3-pro) 0.7.0+, H3 models and face scoring

Both the scan and the restored portrait from [example 02](#02-restore-and-colorize-a-cabinet-card) are included, so you can skip Fibo 2. The workflow notes link to the H3 models. MiniMax H3 Pro 0.7.0 introduced the **Fast Sampling** node used on both video passes.

<p align="center">
  <img src="images/example_animate.webp" width="480" alt="Five-second animation of the restored 1903 portrait of a mother and her two children">
</p>

1. **Review the photo in [QA Gate](nodes.md#qa-gate).** Click a face score to compare that face with the scan. Click **Full photo** to return to the group. **Approve & continue** starts a five-second, 768p video pass.
2. **Review motion and audio in [QA Video Gate](nodes.md#qa-video-gate).** Approve the clip for the optional 1.5× pass, choose **New seed & run** for another take or switch off the higher-resolution branch with [Run If](nodes.md#run-if).

<p align="center">
  <img src="images/qa_gate.webp" width="620" alt="Selecting the mother's score of 0.97, comparing her face with the scan and returning to the group">
</p>

**For your own portrait**, replace both images, set `photo_name` in **Output Names** and edit the web caption. [Web Export](nodes.md#web-export) writes matched before-and-after stills, a streamable MP4, a poster and a JSON manifest with the face scores and approval record.

### 12 Approve held photos from a batch

[Workflow JSON](../examples/12_approve_held_photos_from_a_batch.json)&emsp;[Held takes from 07](#07-restore-a-shoebox-of-photos)&emsp;[Gallery](#workflow-gallery)

**Seconds per photo** on RTX 5080 &emsp; [Face models](nodes.md#face-model-downloads) only

Run [example 07](#07-restore-a-shoebox-of-photos) first. Look for a `_2_review` take under `ComfyUI/output/photo_finish_examples/shoebox/`. [Load Photo From Folder](nodes.md#load-photo-from-folder) uses `held for review` to pair each held scan with its newest take. [QA Gate](nodes.md#qa-gate) scores the faces again without running the sampler.

<p align="center">
  <img src="../examples/12_approve_held_photos_from_a_batch.jpg" width="640" alt="The flaked Wallin family scan beside the saved restoration in the review pass">
</p>

1. Set the queue batch count to `1`, since example 07 left it at `4`, and press **Run** once per photo. The loader skips unheld photos and reports why. Keep going until QA Gate shows a held take.
2. Click the face scores to compare the result with the scan.
3. Choose **Approve & continue** to save `_2_after` and the web files, or **Load image…** to use another take. Both choices save immediately. A loaded image applies to this photo only. On the next scan the gate checks that photo's held take.

**For your own batch**, set **Change: batch output folder** to the folder example 07 saved to, and match [Perspective Correct](nodes.md#perspective-correct)'s `corners_mode` to example 07 so the scan lines up with its take. For takes saved before example 07 included Perspective Correct, use `manual` with full-frame corners.

<details>
<summary>Change a choice after saving</summary>

Both workflows skip photos with a `_2_after` file. To choose again, first remove that photo's `_2_after` file from the output folder. QA Gate remembers your last choice, so simply rerunning the photo repeats it.

- **Choose a different take.** While the panel still shows that photo, click **Load image…** and select the take. This runs the photo again.
- **Return to the held take.** Click **clear** beside the loaded image, set `index` back to that photo and run it.

</details>

[Back to the gallery](#workflow-gallery)&emsp;[Node reference](nodes.md)&emsp;[Photo credits](../README.md#photo-credits)
