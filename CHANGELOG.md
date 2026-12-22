# Changelog

What changed in each Photo Finish release, newest first. Each release's [GitHub release page](https://github.com/bardisty/comfyui-photo-finish/releases) shows the same notes, with the list of merged pull requests under them. Releases before 0.3.1 are only on that page.

## 0.9.0: Queue a whole folder and change the finish in seconds

Load Photo From Folder adds a Queue folder button to run every photo that still needs work, without setting a batch count. Example 07 now reuses saved Fibo results, so you can give a batch a new finish in seconds per photo. You can also mark held photos for a retake and see automatic crops before you run. Restart ComfyUI, reload the page and open fresh copies of the updated examples. Example 05 needs MiniMax H3 Pro 0.9.0 or later.

### Before you update

- **Restart ComfyUI and reload the page.** The new buttons and the early crop preview don't work until you do.
- **Examples 06, 07, 09 and 11** have new connections. Saved copies work as before, so open fresh copies to get them. Example 07 can then reuse its Fibo results, and batches made with an older copy need one more Fibo run first. Examples 06, 09 and 11 save each take as one more full-size PNG (`_2_review`) whenever QA Gate stops.
- **Example 05** needs MiniMax H3 Pro 0.9.0 or later. In a saved copy, pick `Hi-res pass: Euler, 12 steps` again in **Hi-res sampling**.
- **QA Gate** changes the seed only for the photo on screen when you press **New seed & run** in a batch. The seed on the node stays the same for the other photos.

### New

- **Load Photo From Folder** adds a **Queue folder** button that queues one run per photo, past ComfyUI's batch limit of 100, and leaves `index` alone. With `only` set to `not finished`, it queues just the photos that still need a run and tells you how many are finished or waiting for review. Press **Queue folder** again to resume. The loader also reads `_folder.txt` for facts about the whole album, such as "Sweden, around 1900", and puts them before each photo's own notes.
- **Reuse Restoration** is a new node that saves the restore model's result and loads it again whenever the result would come out the same, even after a restart. When it loads a saved result, Fibo, the local prompt writer and Claude don't run. To give a batch a new finish in Example 07, change the finishing nodes, set `only` to `every photo` and press **Queue folder**. In our test, that took 6 to 12 seconds per photo on an RTX 5080 instead of about 3 minutes.
- **QA Gate** adds a **Mark for retake** button in the review queue. The next time you press **Queue folder** in Example 07 with `only` set to `not finished`, the marked photos are restored again with a new seed. Each photo keeps its own seed on later runs.
- **Batch Status** shows which photos are marked for a retake, and lists photos that need attention first.
- **Perspective Correct** shows the crop for an auto mode as soon as you pick a photo in Load Image. Press **Use these corners** to put the handles on the detected corners, so you can move only the one that's off.
- **Fibo Edit Prompt** bypasses the local vision model's loader when you switch `provider` to `claude`, so ComfyUI no longer asks for the 7.3 GB Qwen3.5 9B download. Switching back turns the loader on again.
- **Example workflows** now show a message when you replace the sample photo in a fresh copy. It offers to clear text that describes the sample, such as the known facts and the web caption. In **Output Names**, `photo_name` follows the new file, and a name you typed yourself is never changed.

### Fixed

- **Failed Photo Finish nodes** show the reason on the node or in a message. ComfyUI's own message says only that the node threw an error.
- **Perspective Correct** no longer freezes the browser while you drag a corner of a large photo, or for up to 2 seconds after you let go.
- **QA Gate** keeps **Approve & continue** and **New seed & run** working in a batch after ComfyUI clears its cache, which it does when RAM runs low. Before, the run could end before it reached the gate. In the review queue, the gate now offers a held take that is newer than the finished photo instead of skipping it and counting the photo as approved. Press **Keep finished photo** to leave the photo as it is.
- **Models in subfolders** are found when you open a workflow that uses Photo Finish. Before, ComfyUI could offer to download files you already had.
- **Load Photo From Folder** accepts a folder path pasted with quotes, such as one copied with Windows' Copy as path.

## 0.8.1: Fuller captions, plus Claude Opus 5.6 and Sonnet 5.6

Fibo Edit Prompt no longer drops details like props and clothing from its captions, so Fibo gets a fuller description of your photo. If you use Claude for captions, you can now choose Opus 5.6 or the new default, Sonnet 5.6. QA Gate keeps your choice if the connection drops, and video exports handle more clip sizes and kinds of audio. You don't need to do anything when you update.

### Before you update

- Nothing to do. Your existing workflows still work and keep the Claude model they were saved with.

### New

- **Fibo Edit Prompt** adds Claude Opus 5.6 and Claude Sonnet 5.6 to `claude_model` at the same prices as the 5.5 models. New nodes and Examples 02, 06, 07, 09 and 11 now use Sonnet 5.6 when you set `provider` to `claude`. In our test on the eight sample prints, Sonnet 5.6 was about as accurate as Opus 5.5, the old default, and cost roughly half as much (2 cents a photo instead of 4). Opus 5.6 was the most accurate, at about 5 cents a photo.

### Fixed

- **Fibo Edit Prompt** no longer cuts words out of the middle of a caption. Before, "a plain, light gray background that is softly out of focus behind the subject" could reach Fibo as "a plain". Now it removes a sentence or clause only when the whole thing is about the print, like "visible scratches across the image". The report lists what it shortened or removed.
- **Fibo Edit Prompt** no longer leaves out a prop because its description mentions a person, like "a chair behind the seated woman". It doesn't mistake a "sky blue" dress for a sky anymore.
- **QA Gate** keeps your approval or loaded image if the connection drops while your workflow is running. If the run leaves the queue or stops early, the buttons come back so you can try again.
- **QA Gate** and **Face Identity Check** no longer report a face as added when that same face is already in the original photo but just under the `min_face` size.
- **QA Video Gate** and **Web Export** turn rotated phone clips the right way up and keep every row and column of pixels when a clip has an odd width or height. They also handle more kinds of sound, like uncompressed audio and unusual sample rates.
- **Load Photo From Folder** skips the hidden `._` files that macOS adds to shared folders. If a finished photo also has a newer held take, this node, the review queue and **Batch Status** now say so.
- **Perspective Correct** now finds the photo in `auto: photo inside mount` when the card fills the scan and has uneven color, as on many aged cards. The corner editor also shows photos from subfolders on Windows.
- **Fibo Edit Prompt** now tells you which API key file it can't read, for example one saved by an older Windows PowerShell. If that happens, save the file as UTF-8 text.

## 0.8.0: Check batch progress and resume safely

Batch Status shows which photos are finished, which need review and which still need work. Use Example 07b to check a batch without running the restoration models. For safer retries, open a fresh copy of Example 07. It now marks a photo finished only after Web Export succeeds.

### Before you update

- **Example 07** now waits for Web Export to finish before saving `_2_after`. Saved copies keep their old connections. If an older batch has finished photos with missing web files, follow the [recovery steps](https://github.com/bardisty/comfyui-photo-finish/blob/v0.8.0/docs/examples.md#07-restore-a-shoebox-of-photos).
- **Older batches** still work. Results without a source fingerprint appear as unverified. Check that the input and output folders belong to the same album before resuming.
- **Example workflows** and their sample photos moved from `examples/` to `example_workflows/` in the pack. Update any shortcuts to those files. Your ComfyUI input and output folders stay the same.

### New

- **Batch Status** reports each scan by index and flags damaged files, source mismatches and incomplete web exports. Open [Example 07b](https://github.com/bardisty/comfyui-photo-finish/blob/v0.8.0/docs/examples.md#07b-check-batch-status) in a separate tab, set `folder` and `output_folder` to match Example 07 and press **Run**. Refreshing the report leaves the review queue untouched.
- **Output Names** records a fingerprint of the original scan with new batch results. If two albums both contain `001.png`, the loader can now tell when the saved result belongs to the other scan. In your own workflow, connect both `IMAGE` and `photo_name` directly from Load Photo From Folder to Output Names.

### Fixed

- **Load Photo From Folder** checks saved files on every normal run with `only` set to `not finished`, even in the same ComfyUI session. If the newest held take is unreadable and there is no finished photo, Example 07 generates a new take and keeps the damaged file.
- **QA Gate** keeps **Approve & continue** and **New seed & run** on the displayed photo even if you click while the held take is still saving. If it cannot find the original run, it stops and asks you to check the index.
- **Web Export** restores the previous files if replacing an export fails. If recovery is blocked, the error tells you where to find the backup. To retry an unfinished photo, fix the export settings and reset the index to that photo. Keeping the seed and restoration settings unchanged lets ComfyUI reuse the cached restoration.

## 0.7.0: Review held photos and inspect reconstructed faces

QA Gate now takes you straight to the photos that need review and marks faces that Color Only replaced in full. Open a fresh copy of Example 10 to review a batch, reuse its saved crops and pick up where you left off. You can review older batches without running the restoration again.

### Before you update

- **Example 10** has new connections for the queue, automatic crop matching and the save order. Saved copies keep their existing connections and index controls. In the fresh template, choose the same input and output folders you used in Example 07, set the batch count to `1` and press **Run** once.
- **Examples 06, 07, 09 and 11** now pass repair details to QA Gate. Reopen the templates to see reconstructed faces, or connect Color Only's `details` to QA Gate's `color_only` input in your own workflow. If you switch between images, switch their details too.
- **QA Gate** repeats its checks on runs without a saved manual decision so a retried save includes the hold reasons, repair details and crop information. The sampler can still reuse its cached result.

### New

- **QA Gate** draws a dashed purple outline around each face Color Only replaced in full, even if the face scored green or was too small to score. Select the outline or the **Reconstructed** button to [compare the repair with the scan](https://github.com/bardisty/comfyui-photo-finish/blob/v0.7.0/docs/nodes.md#inspect-reconstructed-faces).
- **QA Gate** adds `hold_reconstructed_faces`, off by default. Turn it on to review every whole-face repair by hand. Automatic approval then requires Color Only to report zero reconstructed faces.
- **Load Photo From Folder** adds `review queue` to `only`. QA Gate shows the filename, progress and saved reason for each hold. **Approve & continue** saves the take, **Load image…** saves a replacement and **Skip for now** moves the photo to the back. Skip the last photo to pause. Press **Run** to resume, even after restarting ComfyUI.
- **Example 10** finds the matching `_1_before` crop for each held take and uses it for both QA Gate and Web Export. If the crop can't be verified, check the alignment with the slider and adjust Perspective Correct if needed. Older PNGs may lack repair markers and hold reasons.
- **QA Gate** asks you to review the photo again if the held take or comparison changes while you're looking at it. It opens the next photo only after the workflow finishes saving.
- **Web Export** includes the locations of reconstructed faces in the manifest when available. Example 10 uses the new `exported` output to wait for the web files before saving the finished photo. If either save fails, fix the error and press **Run** to retry.

### Fixed

- **Load Photo From Folder** no longer counts an empty or unreadable `_2_after` file as a finished photo. If a scan or its newest held take is damaged, the review queue names the file and continues with the other photos. Repair the file and press **Run** to bring it back into review.

## 0.6.1: More reliable face repairs and batch reviews

Color Only now checks each face independently, so repairing one face can't trigger a full replacement of a nearby face. QA Gate shows which face fell short of the approval score. If two photos in a batch used to share an output folder, rerun them to save their results separately.

### Before you update

- **Load Photo From Folder** leaves old results in place. If files such as `Family.jpg` and `family.png` shared a folder, the loader ignores that folder while the names conflict. It also assigns new output names when several filenames in a batch have no letters or digits left after conversion to ASCII, as with `写真.jpg` and `家族.png`. Rerun affected photos and keep the same input files together when resuming or reviewing the batch.

### New

- **Example 08** has a [new walkthrough](https://github.com/bardisty/comfyui-photo-finish/blob/v0.6.1/README.md#try-example-08) that shows how to check a face for redrawn features even when its similarity score is high. Try it with the included scan and restoration without downloading Fibo 2.

### Fixed

- **Color Only** decides which faces need full replacement before expanding any repairs. Detecting the same faces in a different order now gives the same result.
- **Face Identity Check and QA Gate** show extra digits near score thresholds. You can now tell `0.799` from `0.801` at a cutoff of `0.80`. When a score holds a photo for review, QA Gate names the lowest-scoring face and shows the score it needed. Approval rules are unchanged.
- **Load Photo From Folder** adds a short suffix to each conflicting `photo_name` so one photo's results can't cause the loader to skip another photo or show the wrong held take.
- **Perspective Correct** shows the orange crop outline after a successful detection even when Load Image displays a thumbnail. The crop itself is unchanged.
- **Fibo Fast Sampling** reports ranges as percentages of KSampler's steps and shows the minimum step counts for CFG optimizations and velocity forecasting. The old report used a 50-step example. Sampling behavior is unchanged.

## 0.6.0: Smarter automatic cropping for scanned photos

Perspective Correct now crops scans automatically on new nodes, even when only two sides have trim. Saved workflows keep their corner settings. The Fibo examples add a megapixel limit you can adjust, and the faded slide and batch review examples have new numbers.

### Before you update

- **Perspective Correct** starts in `auto: print` on new nodes. Choose `manual` to keep the border or set the crop yourself. Older workflows and API prompts that omit `corners_mode` still use `manual`. If you already use an auto mode, check the orange corners after running. Scans that previously fell back to your handles may now crop automatically.
- **Examples 01, 10 and 12** have moved. The faded slide moves from 10 to 01, and the workflow for approving held photos moves from 12 to 10. Update any links to those workflow files. The old wedding print is no longer bundled. If you saved the old example 01, keep `wedding_party_1920s.jpg` in `ComfyUI/input/` or choose another photo in **Load Image**. You can also [download the wedding print from v0.5.0](https://raw.githubusercontent.com/bardisty/comfyui-photo-finish/v0.5.0/examples/media/wedding_party_1920s.jpg).
- **Examples 02, 06, 07, 09 and 11** need to be opened again from the template browser to get the new **Change: Fibo's max megapixels** control. Saved copies keep their existing limit.

### New

- **Perspective Correct** checks each side of a scan separately when it can't find a uniform background. Both auto modes can remove narrow or stained margins and a thin dark rim. A clear edge on one side helps the node find a faint one on an adjacent side, such as white paper against a pale sky. Sides without a detected edge stay at the frame boundary.
- **Fibo examples** let you adjust the 3.3 MP limit from the Parameters panel. If Fibo invents details, try 2 MP. With **Use Color Only** on, the finished photo keeps the scan's resolution.
- **Comfy Registry** now shows a short summary of each release with a link to the full notes on GitHub.

### Fixed

- **Perspective Correct** now uses the same orientation in the preview and the output when a fixed aspect ratio is selected and the crop's average width and height are equal.

## 0.5.0: Examples with bundled sample photos, QA Gate notifications, and Color Only details in the manifest

Examples now ship with their sample photos and copy them into ComfyUI/input when you open them. QA Gate shows a notification when a run stops at a gate you can't see, no longer picks up runs from other workflow tabs, and Color Only can add its details to Web Export's manifest. Several examples changed their sample folders and output names.

### Before you update

- The registry package is about 9 MB larger because the examples now ship with their sample photos. Opening an example copies those photos into `ComfyUI/input/`. If a file with the same name is already in `ComfyUI/input/`, it stays as it is and is used as the sample.
- Paths and output names changed in several examples:
  - **Examples 07 and 12** now read their four sample scans from `ComfyUI/input/photo_finish_examples/shoebox/` instead of `ComfyUI/input/shoebox/`. If you saved a copy with your own folder, it keeps that folder; only a freshly opened example uses the new one.
  - **Examples 01, 03, 04, 08, and 10** (the quick examples) now name their results with **Output Names**. A freshly opened example saves into a folder named after the photo, such as `output/photo_finish_examples/wedding-party-1920s/`, instead of as `output/photo_finish_examples/wedding_party_finished_00001_.png`. Copies you saved before keep their old names.
  - **Examples 06 and 09** (copies saved with 0.4.1) still load and run, but the link to the sample photo in their **Start here** note no longer opens because `examples/media/wallin_family_1907.jpg` moved to `examples/media/shoebox/wallin_family_1907.jpg`. Open the example again for the updated note.
- In **QA Gate**, the **Approve & continue**, **New seed & run**, and **Load image…** buttons now queue one run each, regardless of the batch count in the Run menu. Before, they queued as many runs as the batch count, each with the next seed or photo.
- In example 12 as it now ships, **Approve & continue** takes a little longer because it re-runs the steps between the loader and **QA Gate** (**Perspective Correct** and the face check) instead of reusing cached results. This lets the loader see that a photo was approved when you go through the batch again. A copy of example 12 saved with 0.4.1 keeps its cached steps.
- **Fibo Edit Prompt** now hides its Claude settings (`claude_model`, `claude_model_custom`, `claude_effort`, `claude_megapixels`) unless `provider` is set to `claude`. Hidden settings are still saved with the workflow and sent with the prompt, so saved workflows and API prompts run as before.
- Everything else loads and runs as before. The new `details` output on **Color Only** comes after its existing outputs, so saved links keep their places, and the new `color_only` input on **Web Export** is optional.

### New

- **Color Only** and **Web Export** can now add a `color_only` record to the exported JSON manifest. Connect the new `details` output on Color Only to the new `color_only` input on Web Export. See the [Web Export reference](https://github.com/bardisty/comfyui-photo-finish/blob/main/docs/nodes.md#web-export).
  - The record includes how much of the photo came from the restoration's detail (`damaged`) and how many faces were mostly lost to damage and taken whole from the restoration (`faces_taken_whole`, a count; `null` when `remove_damage` is off).
  - It also includes how much `repair_mask` and `protect_mask` covered, the color mode, whether padded margins were filled, and how well the restoration lined up with the scan.
  - Examples 06, 07, 09, and 11 connect `details` through a second switch that follows the same "use Color Only" toggle, so the manifest includes the record only when Color Only's result is the one exported.
  - When **QA Gate** passes along an image loaded with **Load image…**, Web Export leaves the record out and says why in its report, because the exported image isn't Color Only's result.
- Opening an example now copies its sample photos into `ComfyUI/input/`, so **Load Image** shows the photo right away and the first run finds it. A toast says what was copied. Examples 07 and 12 copy the four shoebox scans and their notes into `ComfyUI/input/photo_finish_examples/shoebox/`. If you saved a copy of an example with your own photo or folder, the samples aren't copied again.
- **QA Gate** now shows a notification when a run stops at a gate you can't read on screen. This happens when the gate is out of view or collapsed, or when the canvas is zoomed out below 60% (as when a long workflow is fitted to the window).
  - **Go to gate** expands the gate, brings it into view, and zooms in far enough to read it.
  - If a run stops while another workflow tab is open, the notification appears when you switch back to that tab.
  - No notification appears while more runs from the same workflow are queued, such as the rest of a batch.
- **QA Gate** hides its seed picker and **New seed & run** when nothing upstream has a seed to change, such as a gate fed by a loaded photo or a held take.
- Before a run, **QA Gate**'s banner now says what `auto_approve_faces` will do, including that it needs `original` connected to score faces.
- **Perspective Correct**'s corner editor now shows an amber line of text under the editor when its manual corners were set on a different photo than the one that **Load Image** currently loads. The warning clears when you drag a handle or press **Reset**. Workflows saved with 0.4.1 or earlier have no record of the photo, so the warning can appear only after you move a handle or press **Reset** on the right photo.
- The example workflows are easier to set up and adapt:
  - Each **Start here** note covers setup, including how to skip the 7.3 GB Qwen3.5 9B download when you use Claude (bypass the **Vision model** loader with Ctrl+B).
  - Example 09's **Fibo Edit Prompt** shows the black-and-white instruction it sends.
  - Examples 07 and 12 take their output folder from one **Change: batch output folder** node.
  - In examples 06, 07, 09, and 11, **QA Gate** shows Color Only's report only when Color Only's result is the one exported.

### Fixed

- **QA Gate** no longer picks up another workflow's run. With several workflow tabs open (examples 06, 09, and 11 all give their gate the same ID), a run in one tab could show up in another tab's gate, where **Approve & continue** replayed the wrong workflow. Each gate now accepts only runs from its own workflow, including a run that finished while its tab was in the background or that was queued before a page reload.
- **QA Gate** no longer leaves its panel stuck on "Queued" with **Approve & continue** disabled when ComfyUI refuses the run (a validation error or a lost connection) or when you switch to another workflow tab before the run goes out. Instead, the panel goes back to how it was, seed included, and says why, so you can press the button again. Before, switching tabs at that moment could also run the other workflow.
- When any workflow fails to queue, ComfyUI's error dialog no longer names Photo Finish as the likely cause.
- **Perspective Correct**'s editor no longer shows corners found by an `auto` mode over another photo picked in **Load Image** after the run. It shows them only over the photo they were found on.
- Examples 06, 09, and 11 no longer include a **Compare** node that only works with the Modern Node Design (Nodes 2.0) setting. **QA Gate**'s slider already shows the before and after.
- Opening the examples from the template browser no longer logs a workflow schema error.

## 0.4.1: Face checks work on torch 2.16, and Smart Halation glows in each highlight's color

Face Identity Check and QA Gate now work on torch 2.16. Smart Halation tints its glow with each highlight's own color by default; set glow_color to red-orange to keep the old look.

### Before you update

- **Smart Halation** now tints its glow with each highlight's own color by default. Saved workflows that don't set the new `glow_color` input, including copies of example 03 saved before 0.4.1, switch to the new look. To keep the old red-orange glow, set `glow_color` to `red-orange` or reload example 03, which now selects it.
- Everything else loads and runs as before.

### New

- **Smart Halation** adds a `glow_color` input. The default, `source color`, spreads each highlight's own color into the darker areas around it, so cool lights glow cool, nearby glows blend where they overlap, and white highlights stay neutral. Choose `red-orange` for the traditional film halation. See the [Smart Halation reference](https://github.com/bardisty/comfyui-photo-finish/blob/main/docs/nodes.md#smart-halation).

### Fixed

- **Face Identity Check** and **QA Gate** no longer fail on torch 2.16, which can't open the FaceNet weights file the way earlier versions did. The weights are still checked against their SHA-256 digest and read without running any code from the file. See the [security notes](https://github.com/bardisty/comfyui-photo-finish/blob/main/SECURITY.md).
- **Perspective Correct** no longer pulls an automatic crop inward on low-contrast rotated prints, where texture inside the photo could be mistaken for its edge.

## 0.4.0: Batch review, auto corner detection, and Color Only masks

Batch review: example 12 reviews the photos example 07 held back, and Load Photo From Folder can skip finished photos or load only held ones. Perspective Correct can find a print's corners automatically, and Color Only accepts hand-drawn repair and protect masks. Color Only now fades scan texture into outpainted margins by default; set edge_transition to 0 for the old look.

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

Fibo Edit Prompt and Color Only accept API prompts saved before their newer inputs existed, which ComfyUI had refused with "Required input is missing". QA Gate adds ok_above and check_above to match Face Identity Check's face score thresholds. Nothing to change before updating.

### Before you update

- Nothing to do. Saved workflows and API prompts load and run as before.

### New

- **QA Gate** has `ok_above` and `check_above` under its advanced settings, so it colors face scores with the same thresholds as Face Identity Check. They default to Face Identity Check's defaults.
- The full example walkthroughs and the node reference moved out of the README into `docs/examples.md` and `docs/nodes.md`. The shorter README links to both.

### Fixed

- **Fibo Edit Prompt** and **Color Only** accept API-format prompts saved before their newer inputs existed (`claude_megapixels` and `output`, and `color`). Before, ComfyUI refused them with "Required input is missing".
