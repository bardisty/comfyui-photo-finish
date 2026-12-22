# Security

## Reporting

Report vulnerabilities privately through [GitHub's private vulnerability reporting](https://github.com/bardisty/comfyui-photo-finish/security/advisories/new), not in a public issue.

Only the latest release is supported. Fixes ship as a new version rather than a patch to an older release.

## Threat model

Photo Finish runs inside your ComfyUI server and browser frontend. The main trust boundaries are:

- **API credentials.** When `provider` is set to `claude`, **Fibo Edit Prompt** reads an Anthropic API key from `ComfyUI/user/anthropic_api_key.txt`, `ANTHROPIC_API_KEY` / `ANTHROPIC_AUTH_TOKEN`, or `ant auth login`, and sends the resized photo and prompt to the Anthropic API. Keys are never stored in workflow JSON or saved image metadata; anything that leaks a key into logs, reports, workflows, or outputs is a bug.
- **Model downloads.** **Face Identity Check** and **QA Gate** download FaceNet weights from `facenet-pytorch` once, verify the SHA-256 digest, and read them with a restricted unpickler that accepts only a dictionary of tensors, the same guarantee as `torch.load(..., weights_only=True)`. The file is in torch's pre-1.6 format, which `weights_only=True` stopped opening in torch 2.16, so the pack never calls `torch.load` on it. Face detection uses kornia's YuNet detector, which downloads its weights from GitHub on first use.
- **File paths.** **Output Names** and **Web Export** keep writes inside ComfyUI's output folder and reject absolute paths, drive letters, colons, and `..`; bypassing that check is a bug. **Load Photo From Folder** intentionally accepts a full path for local batch runs, so treat ComfyUI's HTTP API as trusted rather than exposing it unauthenticated on a shared network. Its **Queue folder** button asks a server route, `/photo_finish/runs_needed`, which photos in that folder still need a run. The route opens the same files as a queued loader, answers with index numbers, counts and the seeds that retakes were made with, and writes nothing. Those seeds come from the PNGs in the batch output folder, so it passes on only whole numbers for inputs named `seed` or `noise_seed`.
- **Corner preview.** For a photo in Load Image, **Perspective Correct**'s editor asks `/photo_finish/find_corners` where an auto mode would crop it. The route opens the file with Load Image's own code, which refuses paths outside ComfyUI's input, output and temp folders. It answers with the corners, the photo's size and the reason, and writes nothing.
- **Browser extensions.** The scripts in `js/` render node reports, filenames, and QA Gate state in the ComfyUI UI. Any DOM or script injection through workflow inputs, filenames, or model output is a bug. When an example opens, `js/samples.js` copies the sample photos its workflow lists from the pack's `example_workflows/` folder into `ComfyUI/input/` through ComfyUI's upload API. It accepts only relative paths without `..`, writes only inside the input folder and never replaces a file that's already there; anything else is a bug.
