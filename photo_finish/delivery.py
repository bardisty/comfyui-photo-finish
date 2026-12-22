import hashlib
import json
import math
import os
import re
import shutil
import stat
import threading
import unicodedata
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from functools import lru_cache

import numpy as np
import torch
from PIL import Image, ImageOps

from .qa import DETAIL_KEYS, OPTIONAL_DETAIL_KEYS
from .transfer import LEGACY_DETAIL_KEYS as COLOR_ONLY_KEYS


def qa_key(image, text=None):
    """Bind approval to every pixel at Save Image precision, plus the reviewed text."""
    h = hashlib.sha256(saved_image_key(image).encode("ascii"))
    h.update((text or "").encode("utf-8"))
    return h.hexdigest()[:16]


def to_pil(image):
    return Image.fromarray((image[0, ..., :3].float().clamp(0, 1).cpu().numpy() * 255).round().astype(np.uint8))


def fit(w, h, long_side, *, even=True):
    k = long_side / max(w, h)
    if not even:
        return max(1, round(w * k)), max(1, round(h * k))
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
    elif raw.rstrip().endswith("/"):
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


def photo_slug(name):
    folded = unicodedata.normalize("NFKD", (name or "").strip().lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", folded).strip("-")[:60]


@lru_cache(maxsize=1)
def batch_photo_names(names):
    """Output Names inputs for a tuple of source filenames. Reuse them until the directory listing changes."""
    stems = {name: os.path.splitext(name)[0] for name in names}
    groups = {}
    for name, stem in stems.items():
        groups.setdefault(photo_slug(stem), []).append(name)

    # Reserve all ordinary names first. A single empty slug normally uses photo_id's image-based name.
    used = set(groups)
    auto_reserved = "" in used and any(re.fullmatch(r"photo-[0-9a-f]{8}", slug) for slug in used)
    for slug, group in sorted(groups.items()):
        if len(group) == 1 and (slug or not auto_reserved):
            continue
        # Never assign an ambiguous old folder to either photo. Include case and extension in the
        # suffix, and leave room for it within photo_slug's 60 characters.
        prefix = slug[:49].rstrip("-") or "photo"
        for name in sorted(group):
            attempt = 0
            while True:
                key = f"{name}\0{attempt}".encode("utf-8", "surrogatepass")
                candidate = prefix + "-" + hashlib.sha1(key).hexdigest()[:10]
                if candidate not in used:
                    break
                attempt += 1
            used.add(candidate)
            stems[name] = candidate
    return tuple(stems[name] for name in names)


def output_subfolder(folder, label):
    """Output Names' folder as 'a/b', inside the output folder. label names the input in the error, e.g. 'Output Names: folder'."""
    raw = (folder or "").strip().replace("\\", "/")
    if raw.startswith("/") or os.path.isabs(raw) or ":" in raw or ".." in [p.strip() for p in raw.split("/")]:
        raise ValueError(f"{label} is a folder inside ComfyUI's output folder, such as photo_finish/family. "
                         f"Full paths, drive letters, colons and .. aren't allowed; got {folder!r}")
    return "/".join(p for p in raw.split("/") if p.strip() not in ("", ".")) or "photo_finish"


# The one place that knows how a batch's results are named: Output Names' <folder>/<photo>/<photo>_2_after and _2_review,
# plus the save node's counter (SaveImage's _00001_). Load Photo From Folder reads them to skip or pick up photos.
BATCH_ONLY = ["every photo", "not finished", "held for review"]
_SAVED = re.compile(r"_2_(after|review)(?:_(\d+))?_?\.(?:png|jpe?g|webp|avif|tiff?|bmp)", re.IGNORECASE)


@lru_cache(maxsize=4096)
def _readable_result(path, size, modified_ns, changed_ns, inode):
    """Cache only a verdict. A queue checks the same finished photos on every decision."""
    with Image.open(path) as image:
        image.load()  # opening just the header also succeeds on truncated files
    return True


def readable_result(path, info=None):
    """Validate only the files being used as evidence of a completed save."""
    if info is None:
        try:
            info = os.stat(path, follow_symlinks=False)
        except FileNotFoundError:
            return False
    # A temporary lock can clear without changing the file's stamp. Cache successes only.
    try:
        return stat.S_ISREG(info.st_mode) and _readable_result(
            path, info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_ino)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return False


def result_files(photo_dir, pid):
    try:
        names = os.listdir(photo_dir)
    except FileNotFoundError:
        return []
    return [(m[1].lower(), int(m[2] or 0), n) for n in names if n.lower().startswith(pid + "_2_")
            if (m := _SAVED.fullmatch(n[len(pid):]))]


def saved_results(photo_dir, pid, damaged=None, *, review_only=False):
    """{"after": [...], "review": [...]}: the photo's saved file names in photo_dir, oldest first by save counter."""
    found = {"after": [], "review": []}
    files = result_files(photo_dir, pid)
    if review_only and not any(kind == "review" for kind, _, _ in files):
        return found  # no candidate, so even the finished PNG can stay on disk
    for kind, counter, n in files:
        path = os.path.join(photo_dir, n)
        try:
            info = os.stat(path, follow_symlinks=False)
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(info.st_mode):
            continue
        # Keep even a damaged review take in the list. Never substitute an older take for it.
        if kind == "after" and not readable_result(path, info):
            if damaged is not None:
                damaged.append(n)
            continue
        found[kind].append((counter, info.st_mtime_ns, n))
    return {k: [n for *_, n in sorted(v)] for k, v in found.items()}


def batch_skip(only, saved, photo_dir):
    """Why the batch filter passes over this photo, or None to load it."""
    if only == "not finished":
        if saved.get("retake"):  # turned down in the review queue
            return None
        if saved["after"]:
            return "already finished"
        # Example 10 only offers the newest take. If that one is damaged,
        # resume must generate a new one even when an older take still opens.
        if saved["review"] and readable_result(os.path.join(photo_dir, saved["review"][-1])):
            return "held for review"
    if only == "held for review":
        return "already finished" if saved["after"] else None if saved["review"] else "not held for review"
    return None


MANIFEST_SCHEMA = 1   # Web Export's <name>.json: add keys freely, but bump this when one changes meaning or goes away


def _load(text):
    try:
        return json.loads(text)
    except (ValueError, RecursionError):  # malformed or excessively nested metadata in a review PNG
        return None


def _is_qa(value):
    return isinstance(value, dict) and value.get("state") in ("approved", "auto", "override", "held")


def _color_only_record(value):
    """Keep the original count-only records readable. Never draw or export unvalidated coordinates."""
    if not isinstance(value, dict) or not all(k in value for k in COLOR_ONLY_KEYS):
        return None
    # A record can come from a review PNG. Only pass known modes and numeric fields into a web manifest.
    if (value["color"] not in ("colorized", "none", "print tone")
            or value["fit"] not in ("stretch", "cover crop", "center crop") or type(value["padding"]) is not bool):
        return None
    for k in ("damaged", "repair", "protected", "match"):
        v = value[k]
        if v is not None and type(v) is not int and not (type(v) is float and math.isfinite(v)):
            return None
    count = value["faces_taken_whole"]
    if count is not None and (type(count) is not int or count < 0):
        return None
    record = {k: value[k] for k in COLOR_ONLY_KEYS}
    boxes = value.get("reconstructed_faces")
    if count == 0 and "reconstructed_faces" in value and boxes != []:
        return None  # a contradictory zero must never authorize automatic approval
    if count is None and "reconstructed_faces" in value:
        record["reconstructed_faces"] = None
    elif isinstance(boxes, list) and len(boxes) == count and all(
        isinstance(b, list) and len(b) == 4 and all(type(v) in (int, float) for v in b)
        and 0 <= b[0] < b[2] <= 1 and 0 <= b[1] < b[3] <= 1 for b in boxes
    ):
        record["reconstructed_faces"] = boxes
    return record


def parse_details(text):
    """Web Export's details input: (QA Gate's qa record or None, a report line or None). Anything else is left out
    rather than refused: a bypassed QA Gate passes its text input on in place of qa (ComfyUI routes a bypassed node's
    outputs to inputs of the same type), and bypassing it means skip QA, not stop the export."""
    if text is None or not text.strip():
        return None, None
    value = _load(text)
    if _is_qa(value):
        return {k: value[k] for k in (*DETAIL_KEYS, *OPTIONAL_DETAIL_KEYS) if k in value}, None
    if _color_only_record(value):   # the output is called details too
        return None, "details left out of the manifest: that's Color Only's details output, so connect it to color_only"
    return None, (f"details left out of the manifest: {text.strip()[:40]!r} isn't QA Gate's qa output "
                  "(a bypassed QA Gate passes its text there)")


def parse_color_only(text, qa=None):
    """Web Export's color_only input: (Color Only's details record or None, a report line or None). Like details,
    anything else is left out with a report line rather than refused. qa is QA Gate's record from
    details, if any: when the gate passed on an image loaded with Load image… (state override), the exported image
    is the loaded one wherever the gate comes after Color Only, as in the examples, though Color Only's record still
    arrives from the run, so the record is left out too."""
    if text is None or not text.strip():
        return None, None
    value = _load(text)
    record = _color_only_record(value)
    if record:
        if (qa or {}).get("state") == "override":
            return None, ("color_only left out of the manifest: QA Gate passed on an image loaded with Load image…, "
                          "which replaces Color Only's result when the gate comes after it")
        return record, None
    if _is_qa(value):
        return None, "color_only left out of the manifest: that's QA Gate's qa output, so connect it to details"
    return None, f"color_only left out of the manifest: {text.strip()[:40]!r} isn't Color Only's details output"


_HELD_DETAILS = "photo_finish_color_only"
_HELD_REASONS = "photo_finish_held_because"
_HELD_BEFORE = "photo_finish_before"


def pixel_key(rgb):
    # Save Image shares extra_pnginfo with other saves in a run. Only use a record for the exact saved RGB pixels.
    digest = hashlib.sha256(str(rgb.shape).encode("ascii"))
    digest.update(np.ascontiguousarray(rgb))
    return digest.hexdigest()


def saved_image_key(image):
    """Match Save Image's conversion to 8-bit pixels, including truncation."""
    rgb = image[0, ..., :3].cpu()
    if rgb.dtype == torch.bfloat16:   # NumPy has no bfloat16
        rgb = rgb.float()
    rgb = 255. * rgb.numpy()
    return pixel_key(np.clip(rgb, 0, 255, out=rgb).astype(np.uint8))


def remember_held_details(metadata, image, record, reasons=None, original=None):
    """Preserve the original decision even if the review gate uses different scoring settings."""
    if not isinstance(metadata, dict):
        return
    key = saved_image_key(image)
    before = saved_image_key(original) if original is not None else None
    # Save Image shares these dictionaries between branches. A missing field is
    # also a value: if two gates disagree, omit that field for these pixels from
    # then on. Even a third identical gate must not resolve the ambiguity.
    for field, value in ((_HELD_DETAILS, record), (_HELD_REASONS, reasons or None), (_HELD_BEFORE, before)):
        records = metadata.setdefault(field, {})
        if isinstance(records, dict):
            records[key] = value if records.get(key, value) == value else None


def held_review(im):
    """Only read the repair record, hold reasons and original fingerprint for this take's pixels."""
    records = {}
    for field in (_HELD_DETAILS, _HELD_REASONS, _HELD_BEFORE):
        text = im.info.get(field)
        value = _load(text) if isinstance(text, str) else None
        if isinstance(value, dict):
            records[field] = value
    if not records:
        return "", [], None
    key = pixel_key(np.asarray(im.convert("RGB")))
    record = _color_only_record(records.get(_HELD_DETAILS, {}).get(key))
    reasons = records.get(_HELD_REASONS, {}).get(key)
    if not isinstance(reasons, list) or not all(isinstance(s, str) and 0 < len(s) <= 512 for s in reasons):
        reasons = []
    before = records.get(_HELD_BEFORE, {}).get(key)
    if not isinstance(before, str) or not re.fullmatch(r"[0-9a-f]{64}", before):
        before = None
    return json.dumps(record) if record else "", reasons[:10], before


def saved_crops(photo_dir):
    """Only consider this photo's _1_before PNGs. Never read a path from PNG metadata."""
    if not os.path.isdir(photo_dir):
        return []
    pid = os.path.basename(os.path.normpath(photo_dir))
    pattern = re.compile(re.escape(pid) + r"_1_before(?:_(\d+))?_?\.png", re.IGNORECASE)
    with os.scandir(photo_dir) as entries:
        names = [(int(m[1] or 0), e.name) for e in entries
                 if (m := pattern.fullmatch(e.name)) and e.is_file(follow_symlinks=False)]
    return [name for _, name in sorted(names, reverse=True)]


def matching_crop(photo_dir, before):
    """A rerun can save another scan without a held take. The two counters are independent."""
    if before:
        for name in saved_crops(photo_dir):
            try:
                with Image.open(os.path.join(photo_dir, name), formats=["PNG"]) as source:
                    rgb = np.asarray(ImageOps.exif_transpose(source).convert("RGB"))
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
                continue  # a missing, damaged or incomplete save must not prevent review
            if pixel_key(rgb) == before:
                return torch.from_numpy(rgb.astype(np.float32)).div_(255)[None], name
    return None, None


def held_details(im):
    """A missing, edited or older review PNG can still be reviewed without reconstruction markers."""
    return held_review(im)[0]


def _export_directory(folder, kind):
    # On Windows a tempfile directory has a private ACL. Files keep that ACL
    # when moved, so let both staged files and rollback copies inherit from web/.
    directory = os.path.join(folder, f".photo-finish-{kind}-{uuid.uuid4().hex}")
    os.mkdir(directory, mode=0o777 if os.name == "nt" else 0o700)
    return directory


@contextmanager
def export_stage(folder):
    stage = _export_directory(folder, "export")
    try:
        yield stage
    finally:
        shutil.rmtree(stage, ignore_errors=True)


_publish_lock = threading.Lock()


def publish_export(stage, folder, names):
    """Install a complete staged export, manifest last. Roll back even a partially installed set."""
    sizes = [os.path.getsize(os.path.join(stage, name)) for name in names]
    if not all(sizes):
        raise OSError("Web Export: an exported file was empty. The previous export is unchanged.")

    with _publish_lock:
        backup = _export_directory(folder, "backup")
        installed = []
        keep_backup = False
        try:
            for name in names:
                target = os.path.join(folder, name)
                previous = None
                if os.path.lexists(target):
                    info = os.stat(target, follow_symlinks=False)
                    if not stat.S_ISREG(info.st_mode):
                        raise OSError(f"Web Export: {target} is not a regular file.")
                    # A hard link shares the read-only attribute. We could neither
                    # replace this target nor clean up its backup on Windows.
                    if os.name == "nt" and info.st_file_attributes & stat.FILE_ATTRIBUTE_READONLY:
                        raise PermissionError(f"Web Export: {target} is read-only.")
                    previous = os.path.join(backup, name)
                    try:
                        os.link(target, previous)  # keep even a large video without duplicating it
                    except OSError:
                        shutil.copy2(target, previous)  # volumes without hard links
                os.replace(os.path.join(stage, name), target)
                installed.append((target, previous))
        except BaseException:
            for target, previous in reversed(installed):
                try:
                    if previous is None:
                        os.unlink(target)
                    else:
                        os.replace(previous, target)
                except OSError:
                    keep_backup = True  # still attempt to restore the other files
            if keep_backup:
                raise OSError(f"Web Export: rollback was incomplete. Recover the previous files from {backup}.")
            raise
        finally:
            if not keep_backup:
                shutil.rmtree(backup, ignore_errors=True)
    return sum(sizes)


def write_manifest(path, data):
    data = dict(data, created=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    return data
