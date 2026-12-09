import hashlib
import json
import os
from datetime import datetime, timezone

import numpy as np
import torch
from PIL import Image


def qa_key(image, text=None):
    """A short fingerprint of what is being approved. Coarse on purpose (32x32, 4 bits per channel),
    so a re-run that differs by GPU noise keeps its approval, while a new seed or prompt doesn't."""
    small = torch.nn.functional.interpolate(image[:1, ..., :3].movedim(-1, 1).float(), size=(32, 32), mode="area")
    h = hashlib.sha1((small.clamp(0, 1) * 15).round().to(torch.uint8).cpu().numpy().tobytes())
    if text:
        h.update(text.encode("utf-8"))
    return h.hexdigest()[:16]


def to_pil(image):
    return Image.fromarray((image[0, ..., :3].clamp(0, 1).cpu().numpy() * 255).round().astype(np.uint8))


def fit(w, h, long_side):
    k = long_side / max(w, h)
    return max(2, round(w * k / 2) * 2), max(2, round(h * k / 2) * 2)


def save_still(im, path, fmt, quality):
    if fmt == "avif":
        try:
            im.save(path, "AVIF", quality=quality, speed=6)
        except (KeyError, OSError) as e:
            raise RuntimeError("Web Export: this ComfyUI's Pillow can't write avif. Set image_format to webp, or "
                               "update Pillow (11.3 or later).") from e
    elif fmt == "webp":
        im.save(path, "WEBP", quality=quality, method=5)
    else:
        im.convert("RGB").save(path, "JPEG", quality=quality, optimize=True, progressive=True)


def resolve(output_dir, prefix):
    """'photo_finish/pilot/web/pilot' -> (absolute folder inside output_dir, 'pilot'). A full path, a drive letter, a colon
    or .. is refused rather than quietly folded into output_dir, so the files never land somewhere other than typed."""
    refused = ValueError(f"Web Export: prefix is a folder and file name inside ComfyUI's output folder, such as "
                         f"photos/family/photo. Full paths, drive letters, colons and .. aren't allowed; got {prefix!r}")
    raw = (prefix or "").replace("\\", "/")
    if raw.lstrip().startswith("/") or os.path.isabs(raw.strip()) or ":" in raw or ".." in [p.strip() for p in raw.split("/")]:
        raise refused
    parts = [p for p in raw.split("/") if p.strip() not in ("", ".")]
    if not parts:
        parts = ["photo_finish", "web", "photo"]
    elif raw.rstrip().endswith("/"):                 # a folder: the files get the default name
        parts.append("photo")
    out = os.path.abspath(output_dir)
    folder = os.path.abspath(os.path.join(out, *parts[:-1]))
    try:
        inside = os.path.commonpath([folder, out]) == out
    except ValueError:                      # different drives
        inside = False
    if not inside:
        raise refused
    return folder, parts[-1]


def write_manifest(path, data):
    data = dict(data, created=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    return data
