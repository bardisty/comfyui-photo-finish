<p align="center"><img src="docs/images/icon.png" width="128" alt=""></p>

<h1 align="center">Photo Finish</h1>

Photo Finish is a set of ComfyUI nodes for restoring old photos and finishing them so they look like photographs
again. The finishing nodes measure each image and correct it toward a target, so one setting works for photos that
start out very different. The restoration nodes straighten a print, keep the original's detail under new color and
repairs, write edit prompts for Fibo 2, and check that faces still look like the same people. Approval gates pause a
long pipeline until you've looked at the result.

![A Swedish family portrait from around 1907, a father with his four daughters and their late mother in an inset, wiping between the flaked, scratched scan and the restored color photo](docs/images/hero.webp)

*A family portrait from Sweden, around 1907, repaired and colorized by Fibo 2 in
[example 06](#restore-a-damaged-family-photo). Color Only kept the scan's own detail except where the print had
flaked, so five of the six faces score 0.84 to 0.98 against the scan.*

## Install

Search for Photo Finish in ComfyUI-Manager and install it, then restart ComfyUI. To install it by hand, clone this repo
into `ComfyUI/custom_nodes/` and install `requirements.txt` with ComfyUI's Python. The only package it adds is
`anthropic`, for Claude.

If ComfyUI listens on your network (`--listen 0.0.0.0`, for example), ComfyUI-Manager won't install a registry
version that its security scan flagged. To allow this pack, add the line `photo-finish` to `nodepack-whitelist.list`
next to ComfyUI-Manager's `config.ini` (in `ComfyUI/user/__manager/`).

- Describe Scene Colors and Fibo Edit Prompt use a vision model loaded with Load CLIP (for example Qwen3.5). Fibo Edit
  Prompt can use Claude instead, which needs an API key. See Credentials below.
- The first time they run, Face Identity Check and the QA Gate's face scores download FaceNet weights (about 110 MB)
  and kornia's small YuNet face detector. So do Fibo Edit Prompt with subject_detail on auto and Color Only with
  remove_damage on. See Face recognition weights below.

## Examples

The workflows are in [examples/](examples) and their photos in [examples/media/](https://github.com/bardisty/comfyui-photo-finish/tree/main/examples/media). Copy the photos
straight into `ComfyUI/input/` (the `shoebox` folder too, as `ComfyUI/input/shoebox/`); GitHub can't download a folder,
so the quickest way to get them all is the [repo as a zip](https://github.com/bardisty/comfyui-photo-finish/archive/refs/heads/main.zip).
Then drag a workflow into ComfyUI, or open it from ComfyUI's template browser, where the examples are listed under
photo-finish. The times are on an RTX 5080.

The before-and-after compare at the end of most examples needs Nodes 2.0 (Settings > Comfy > Nodes 2.0 > Modern Node
Design). In the classic look it shows only a placeholder, and the save node next to it shows the result.

| Example | Shows | Needs | Time |
| --- | --- | --- | --- |
| [01 Finish a faded print](examples/01_finish_a_faded_print.json) | The Smart nodes | No models | 20 s |
| [02 Restore and colorize a cabinet card](examples/02_restore_and_colorize_a_cabinet_card.json) | Perspective Correct, Fibo Edit Prompt, Color Only, Face Identity Check | Fibo 2, Qwen3.5 | 7 min |
| [03 Finish a generated image](examples/03_finish_a_generated_image.json) | The Smart nodes on a render | No models | A few seconds |
| [04 Straighten a phone photo of a framed print](examples/04_straighten_a_phone_photo_of_a_framed_print.json) | Perspective Correct | No models | A few seconds |
| [05 Approve, animate and publish a restored photo](examples/05_approve_animate_and_publish.json) | QA Gate, QA Video Gate, Run If, Web Export | [MiniMax H3 Pro](https://github.com/bardisty/comfyui-minimax-h3-pro), the H3 models | 19 min |
| [06 Restore a damaged family photo](examples/06_restore_a_damaged_family_photo.json) | The whole job, from scan to web files, with Color Only's damage removal | Fibo 2, an Anthropic API key | 7 min |
| [07 Restore a shoebox of photos](examples/07_restore_a_shoebox_of_photos.json) | Example 06 on a folder of photos, one per run, with Load Photo From Folder | Fibo 2, an Anthropic API key | 7 min a photo |

### Finish a faded print

The Smart nodes take the yellow cast out of a 1920s wedding portrait, give it back a deep black, and add grain sized
for a medium-format negative.

![A 1920s wedding portrait, wiping between the yellowed print and the finished one](docs/images/example_print.webp)

Each node prints what it measured and changed. Here Smart Color Balance applied RGB gains of 0.88, 1.01 and 1.17, and
Smart Tone moved the black point from 0.169 to 0.103. Smart Saturation and Smart Grain left the print alone, because
it's nearly monochrome and already grainier than the target.

### Restore and colorize a cabinet card

Perspective Correct crops the photo off its card, Fibo Edit Prompt writes the prompt with a local vision model, and
Fibo 2 restores and colorizes the photo at 3.3 MP. The Smart nodes finish it, and Face Identity Check compares each
face with the scan.

![A cabinet card of a mother and her two children from 1903, wiping between the faded scan and the restored color photo](docs/images/example_card.webp)

![The restore workflow in ComfyUI: cropping, sizing, the prompt and Fibo on top, and Color Only, the finish and the face check below](docs/images/workflow_restore.png)

Fibo redraws everything, faces included. Turn on Use Color Only to keep the scan's detail instead, with only Fibo's
color and broad light and shade on top. Faces keep their exact features, and so do the dust and scratches, unless you
also turn on remove_damage, as example 06 does.

![Two faces from the card, as the scan, Fibo's result and Color Only's result](docs/images/color_only.jpg)

![The finished photo with a green box and a similarity score on each face](docs/images/face_check.jpg)

It needs Fibo 2 Dev, its text encoder and flux2-vae from [Comfy-Org/Fibo-2.0](https://huggingface.co/Comfy-Org/Fibo-2.0),
and Qwen3.5 9B from [Comfy-Org/MOSS-Image](https://huggingface.co/Comfy-Org/MOSS-Image).

### Finish a generated image

Like most generated images, this render from Z-Image Turbo is too clean to pass for a photograph.

![A generated image of a woman at a café at dusk, wiping between the render and the finished image](docs/images/example_generated.webp)

The render's flattest areas had a sixth of the fine texture of 35mm ISO 400 film, and its blacks stopped at a milky
0.119. Smart Grain added the missing grain, Smart Tone moved the black point to 0.084, and Smart Halation put a faint glow around the
lights. Smart Color Balance is left out, because a render has no color cast to remove.

![The woman's face at 100% in the render and after Photo Finish, which added grain and deepened the shadows](docs/images/generated_crop.jpg)

### Straighten a phone photo of a framed print

This one starts from a phone photo of a framed print, taken at an angle through the glass. Drag Perspective Correct's
four handles onto the edge of the picture inside the frame, and it flattens the print.

![Perspective Correct's editor: the four handles are dragged from the photo's corners onto the print's, and the preview beside it straightens into a flat print](docs/images/corner_pin.webp)

![A framed portrait of a pilot photographed at an angle, next to the flat, finished print](docs/images/example_framed.jpg)

Perspective Correct worked out the print's proportions and snapped them to a standard 3.5x5. Smart Color Balance took
out the warm cast, and Smart Tone cleared most of the haze from the glare.

### Approve, animate and publish a restored photo

This one animates example 02's restored card with the nodes from my
[MiniMax H3 Pro](https://github.com/bardisty/comfyui-minimax-h3-pro) pack. It stops twice so that you can check the
work before the slow parts run.

![The mother and her children from the card, moving: the girl turns to her brother, the mother smiles down at them and the boy grins](docs/images/example_animate.webp)

QA Gate shows the restored photo against the scan, with a score on each face. Once you approve it, a first pass
renders 5 seconds at 768p. QA Video Gate plays that pass with its sound, and the hi-res pass runs only after you
approve it. Web Export then writes the files for a web page.

![QA Gate waiting for approval: the slider is dragged between the scan and the restored photo, with a score on each face, then Approve & continue turns the banner green](docs/images/qa_gate.webp)

The restored photo is in examples/media, so this example doesn't need Fibo 2. The workflow's notes list the H3 models,
with links.

### Restore a damaged family photo

This example made the image at the top. It does the whole job on a badly damaged print, from the scan to the files
for a web page. Claude writes the prompt, Fibo 2 repairs and colorizes the photo, and Color Only keeps the scan's own
faces and detail everywhere except where the print was damaged. The finished photo and the web files are saved only
once you approve the result at QA Gate.

![The father's face in four panels: the flaked scan, the damage Color Only found marked in red, Fibo's repaired but redrawn face, and the final result with his face from the scan and Fibo's repair in the damaged spots](docs/images/family_damage.jpg)

Color Only found damage in a third of the photo and took Fibo's repair there. The young woman in front had lost
most of her face to flaking, so Color Only took her whole face from Fibo. Its report says so, and QA Gate flags her
face at 0.34, so you know to check it by eye.

### Restore a shoebox of photos

This example runs example 06's restoration on a whole folder. Load Photo From Folder loads one photo per run, and a
text file next to a photo becomes its known facts. Set the queue's batch count to the number of photos and press Run once.

QA Gate passes a photo on its own when every face scores 0.80 or more, and it's saved. A doubtful one is saved for
review instead, and the batch carries on.

![Four scans from the shoebox folder above their results: a North Carolina family, three schoolgirls in Taiwan and two women in Miaoli were saved with face scores of 0.96 or more, and the Wallin family was held for review with one face at 0.53](docs/images/shoebox.jpg)

## Nodes

### Finishing

The finishing nodes work best in the order listed here, from Smart Color Balance to Smart Grain.

**Smart Color Balance** removes a color cast. It reads the tint of the image's most neutral pixels and corrects it
with white-balance gains in linear light. When even the most neutral pixels are clearly colored, as in a scene full of
grass and sky, it corrects less.

**Smart Tone** moves the black and white points toward targets, with a smooth roll-off at both ends instead of
clipping. Hue and chroma are kept.

**Smart Saturation** moves the image's colorfulness toward a target, so vivid and dull photos end up alike. Like a
vibrance control, it cuts vivid colors hardest, lifts muted colors most and holds back skin. It can match a reference
image instead of the target.

**Smart Halation** adds the red-orange glow that film shows around bright highlights. Only glow past a highlight's
edge is added, so a large blown-out sky doesn't turn orange, and a photo with no bright highlights gets none.

**Smart Grain** adds film grain sized in millimeters on the film format you choose, so it looks the same at any
output resolution. It measures the texture already in the image's flattest areas and adds only the difference. Put it
last, after any resizing.

### Restoration

**Perspective Correct** straightens a photo of a print that was taken at an angle. You drag four handles
onto the print's corners in the editor, and it can recover the print's real proportions and snap to a standard print
size.

**Describe Scene Colors** asks a vision model for the natural colors of the photo's setting ("blue sky, green lawn,
clear water"). It never describes the people. A filter drops phrases about people, animals, clothing and vehicles, and
a yes/no check confirms sky, clouds, water and snow before they're kept. Its scene_prompt output is a sentence to add to
the end of your restore prompt, for example with a text concatenate node before the text encoder.

**Fibo Edit Prompt** writes an edit prompt in the format that Fibo 2 was trained on, which is a structured caption
of the finished photo plus a short instruction. Close portraits get full detail, while groups and distant people are
only mentioned in general terms, because Fibo 2 tends to invent people when small figures are described in detail.

**Color Only** takes the color and broad light and shade from a colorized image, and the fine
detail from the original at full resolution. Faces keep their exact features, expressions and grain. It finds where
the colorized frame sits in the original by itself, even if the image was stretched or cropped for the colorizer.
With remove_damage on, it takes the colorized image's detail wherever the original has dust, scratches, cracks or
flaking that the colorizer repaired, and outputs a mask of those places.

**Face Identity Check** compares every face in the result with the same face in the original and flags faces that
drifted toward someone else. Both images are compared in grayscale, so colorizing doesn't count as a change.

### Pipeline

**Load Photo From Folder** loads one photo per run from a folder, in name order, and its index goes up by one after
each run, so a queue of runs works through the folder. A text file with the same name as a photo comes out of its
`notes` output, which can feed Fibo Edit Prompt's known facts.

**Output Names** gives every save node a filename prefix that keeps each photo's outputs together in one
folder, with intermediate passes and web files in their own subfolders.

**QA Gate** stops the run until you approve the image. It shows the image with a slider against the original, face
similarity scores and any text. Approving re-runs the workflow, and since everything before the gate is cached, only
what comes after it runs. Approval belongs to that exact image, so a new seed or prompt locks the gate again. With
auto_approve_faces set, it passes an image on its own when every face was judged and scored high enough, with none
missing, added or too small to judge. Its `held` output marks the rest, so a batch can save them for review.

**QA Video Gate** does the same for a video, with its sound, for example before a paid upscale.

**Web Export** writes web-ready files with fixed names. They are the before and after images at the same size, the
video as an MP4 that starts playing while it downloads, a poster frame, and a JSON file that lists them.

**Run If** passes a value on only when a condition is on. When it's off, nothing upstream of the value runs, and every
node that uses it is skipped, so you can switch a whole branch on and off.

## Credentials

With Claude selected, Fibo Edit Prompt looks for a key in this order and uses the first one it finds.

1. The file `anthropic_api_key.txt` in the ComfyUI user folder (`ComfyUI/user/`).
2. `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` in ComfyUI's environment. ComfyUI only sees a variable that was set
   before it started, so restart it after setting one.
3. An `ant auth login` profile.

No key is ever saved in a workflow.

## Face recognition weights

Face Identity Check uses FaceNet (InceptionResnetV1) from
[facenet-pytorch](https://github.com/timesler/facenet-pytorch), whose code is MIT licensed. The weights were trained on
the VGGFace2 dataset, which is licensed for non-commercial research only, so check whether that fits your use. They
are downloaded from facenet-pytorch's release the first time a face is compared, checked against a SHA-256 hash, and
kept in `models/facenet/` in your ComfyUI models folder.

## Photo credits

- The cabinet card is by Koene & Co. of Batavia, 28 September 1903, from the
  [Rijksmuseum](https://commons.wikimedia.org/wiki/File:Portret_van_vermoedelijk_een_moeder_met_haar_twee_kinderen,_RP-F-F18867.jpg).
- The wedding party is from 1920 to 1930, from the
  [State Library of Queensland](https://www.flickr.com/photos/statelibraryqueensland/8471996650/) on Flickr Commons.
- The Wallin family is by Carl Jette, around 1907, from
  [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Sofia_Jansdotter_Wallin_family.jpg).
- Lu Yuye and her classmates are by Peng Ruilin, Taiwan, 1931 to 1935, and the two women in Miaoli are by Zhang
  A-xiang, Taiwan, 1940 to 1945, both from Wikimedia Commons
  ([classmates](https://commons.wikimedia.org/wiki/File:Portrait_photo_of_Lu_Yuye_with_classmates.jpg),
  [two women](https://commons.wikimedia.org/wiki/File:Women_in_dresses_in_By%C5%8Dritsu.jpg)).
- The family with three children is from the J. C. Knowles Collection at the
  [State Archives of North Carolina](https://www.flickr.com/photos/north-carolina-state-archives/8720643985/), with no
  known copyright restrictions.

The others are in the public domain.

## Tests

The tests cover the pure modules (perspective, color, Color Only and its damage removal, grain and halation,
padding, captions, image sizes and Web Export's folder) and don't need ComfyUI. Most are property tests, in which
[Hypothesis](https://hypothesis.readthedocs.io) generates inputs and shrinks any failure to a minimal case. One test
runs the corner-pin editor's JavaScript with bun or node and checks that its preview matches the server's output size.
It's skipped if neither is installed.

```sh
pip install pytest hypothesis   # into a Python that has torch, numpy and Pillow
pytest                          # from the repo root
pytest --hypothesis-profile=thorough   # 2000 examples per test instead of 100
```

## License

GPL-3.0-or-later, the same license as ComfyUI. See [LICENSE](LICENSE).
