import hashlib
import re
import unicodedata

import torch

import comfy.model_management

CATEGORY = "image/photo finish"


def _run(image, fn):
    device = comfy.model_management.get_torch_device()
    outs, infos = [], []
    for img in image:
        rgb = img[..., :3].to(device, torch.float32)
        out, info = fn(rgb)
        if img.shape[-1] > 3:
            out = torch.cat([out, img[..., 3:].to(device, out.dtype)], -1)
        outs.append(out.to(comfy.model_management.intermediate_device(), image.dtype))
        infos.append(info)
    return torch.stack(outs), infos


def _report(node, lines):
    """The report text. Nodes also return it as ui text (_ui), which js/run_info.js shows on the node itself."""
    return "\n".join(lines)


def _ui(text, extra=None):
    return {**(extra or {}), "text": [text]}


def _batch_prefix(i, n):
    return f"[{i + 1}/{n}] " if n > 1 else ""


def _verdict(s, ok_above, check_above):
    return (("same person", (60, 200, 90)) if s >= ok_above else
            ("check", (240, 200, 40)) if s >= check_above else ("likely changed", (235, 60, 50)))


def _face_summary(faces, small, min_face, ok_above, check_above):
    """Report lines and the lowest similarity (0 when a face vanished or was added, 1 when there's nothing to judge)."""
    lines, sims = [], []
    for n, f in enumerate(faces, 1):
        s = f["similarity"]
        if s is not None:
            sims.append(s)
        verdict = f["note"] if s is None else _verdict(s, ok_above, check_above)[0]
        lines.append(f"face {n}: {f'{s:.2f} ' if s is not None else ''}{verdict}")
    if small:
        lines.append(f"{small} face{'s' if small > 1 else ''} too small to judge (under {min_face}px)")
    if not faces:
        lines.insert(0, "no faces large enough to check" if small else "no faces found")
    missing = sum(f["note"] == "face not found in the result" for f in faces)
    extra = sum(f["note"] == "face in the result that isn't in the original" for f in faces)
    matched = min(sims) if sims else 1.0
    lowest = 0.0 if missing or extra else matched  # a missing or invented face is a change, whatever the others score
    if missing:
        lines.insert(0, f"{missing} face{'s' if missing > 1 else ''} from the original not found in the result"
                        + (f"; the others' lowest similarity is {matched:.2f}" if sims else ""))
    elif sims:
        lines.insert(0, f"lowest similarity {matched:.2f}: " + ((f"check the added face{'s' if extra > 1 else ''}" if extra else "all same person")
                                                             if matched >= ok_above else
                                                             "check the flagged faces" if matched >= check_above else "a face likely changed"))
    if extra:
        lines.insert(1 if (missing or sims) else 0,f"{extra} face{'s' if extra > 1 else ''} in the result that the original doesn't have")
    return lines, lowest


def _shape_note(original, result):
    """A report line when the two images aren't the same frame, the usual reason faces go missing in the check."""
    (h0, w0), (h1, w1) = original.shape[1:3], result.shape[1:3]
    if abs(w0 / h0 - w1 / h1) / (w1 / h1) <= 0.03:
        return []
    return [(f"original ({w0}x{h0}) and result ({w1}x{h1}) aren't the same shape: connect the same crop as original, "
             "or faces may not line up")]


def photo_id(name, image=None):
    folded = unicodedata.normalize("NFKD", (name or "").strip().lower()).encode("ascii", "ignore").decode()  # é -> e
    slug = re.sub(r"[^a-z0-9]+", "-", folded).strip("-")[:60]
    if slug:
        return slug
    if image is None:
        return "photo"
    small = torch.nn.functional.interpolate(image[:1, ..., :3].movedim(-1, 1).float(), size=(32, 32), mode="area")
    q = (small.clamp(0, 1) * 15).round().to(torch.uint8).cpu().numpy().tobytes()
    return "photo-" + hashlib.sha1(q).hexdigest()[:8]
