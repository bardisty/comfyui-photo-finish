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
