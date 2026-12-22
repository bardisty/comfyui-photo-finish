"""Match a batch's saved results to the full scan, before any cropping or restoration."""
import errno
import json
import os
import re
import stat
import threading
import time
import uuid
from functools import lru_cache

import numpy as np
from PIL import Image, ImageOps
import torch

from . import delivery


READ_ERRORS = (OSError, ValueError, SyntaxError, Image.DecompressionBombError)
SOURCE = ".photo-finish-source.sha256"
UNVERIFIED = "No source fingerprint. Check that the input and output folders belong to the same batch."


class SourceConflict(ValueError):
    """Block use of a folder when its recorded source cannot be confirmed."""


def from_loader(prompt, node_id):
    """Use only the loader's original image and name together, as in Examples 07 and 10."""
    inputs = (prompt or {}).get(str(node_id), {}).get("inputs", {})
    image = inputs.get("image")
    if not isinstance(image, list) or len(image) != 2 or image[1] != 0:
        return False
    return (inputs.get("photo_name") == [image[0], 1]
            and prompt.get(str(image[0]), {}).get("class_type") == "PhotoFinishLoadPhotoFromFolder")


def read_scan(path, with_details=False):
    with Image.open(path) as source:
        im = ImageOps.exif_transpose(source)
    if im.mode.startswith("I"):  # 16-bit scans
        a = np.asarray(im, dtype=np.float32) / 65535
        a = np.repeat(a[..., None], 3, -1) if a.ndim == 2 else a[..., :3]
    else:
        a = np.asarray(im.convert("RGB"), dtype=np.float32) / 255
    image = torch.from_numpy(a)[None]
    return (image, *delivery.held_review(im)) if with_details else image


def source_key(image):
    # Hash exactly the oriented RGB values used by the loader, including low bits of 16-bit scans.
    return delivery.pixel_key(np.asarray(image[0, ..., :3].cpu().numpy(), dtype="<f4"))


@lru_cache(maxsize=4096)
def _scan_key(path, size, modified_ns, changed_ns, inode):
    # A queue revisits each candidate on every decision. Cache the digest, never the pixels.
    return source_key(read_scan(path))


def file_stamp(path):
    s = os.stat(path)
    return s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_ino


def scan_key(path):
    return _scan_key(path, *file_stamp(path))


def recorded_key(directory):
    marker = os.path.join(directory, SOURCE)
    try:
        info = os.stat(marker, follow_symlinks=False)
    except FileNotFoundError:
        return None
    if stat.S_ISREG(info.st_mode):
        with open(marker, "rb") as f:
            value = f.read(67)
        if info.st_size <= 66 and re.fullmatch(rb"[0-9a-f]{64}(?:\r?\n)?", value):
            return value[:64].decode("ascii")
    raise SourceConflict(f"invalid source fingerprint ({SOURCE})")


def check_source(recorded, current):
    if recorded != current:
        raise SourceConflict("source mismatch")


class OutputGuard:
    """Invalidate cached save paths when their on-disk source record changes.

    ComfyUI fingerprints a node before resolving linked names and folders. Remember
    the destinations validated by execute for this node ID, including those an LRU
    cache could replay. Retire the whole key when dropping any destination.
    """

    def __init__(self):
        self.lock = threading.Lock()
        self.reset()

    def reset(self):
        self.token = uuid.uuid4().hex
        self.sources = {}

    def remember(self, directory, key):
        with self.lock:
            if directory not in self.sources and len(self.sources) >= 8:
                self.reset()
            self.sources[directory] = key

    def fingerprint(self):
        with self.lock:
            try:
                for directory, expected in self.sources.items():
                    if recorded_key(directory) != expected or (
                        expected is None and not delivery.result_files(directory, os.path.basename(directory))
                    ):
                        self.reset()
                        break
            except (OSError, SourceConflict):
                self.reset()  # execute must retry the check and report any error
            return self.token


@lru_cache(maxsize=128)
def output_guard(node_id):
    return OutputGuard()


def _write_source(path, key):
    stream = open(path, "x", encoding="ascii", newline="\n")
    try:
        with stream:
            stream.write(key + "\n")
    except BaseException:
        os.unlink(path)  # we created this file, including on a failed flush or close
        raise


def _claim_source(directory, key):
    """Publish a complete marker without ever replacing a competing claim."""
    marker = os.path.join(directory, SOURCE)
    temp = marker + "." + uuid.uuid4().hex + ".tmp"
    _write_source(temp, key)
    try:
        if os.name == "nt":
            os.rename(temp, marker)  # Windows rename refuses an existing destination
        else:
            try:
                os.link(temp, marker)
            except OSError as error:
                if error.errno not in (errno.EPERM, errno.ENOTSUP, errno.EOPNOTSUPP, errno.ENOSYS):
                    raise
                # Some removable drives cannot hard-link. Keep exclusive creation
                # and clean up a failed write even where publication isn't atomic.
                _write_source(marker, key)
    finally:
        try:
            os.unlink(temp)
        except FileNotFoundError:
            pass  # renamed on Windows


def reserve_source(directory, pid, image, guard=None):
    """Claim a new results folder once. Never assign today's scan to an unmarked older result."""
    recorded = recorded_key(directory)
    if recorded is not None:
        check_source(recorded, source_key(image))
        if guard:
            guard.remember(directory, recorded)
        return True
    if delivery.result_files(directory, pid):
        if guard:
            guard.remember(directory, None)
        return False
    key = source_key(image)
    os.makedirs(directory, exist_ok=True)
    try:
        _claim_source(directory, key)
    except FileExistsError:  # another batch may have claimed this name first
        check_source(recorded_key(directory), key)
    if guard:
        guard.remember(directory, key)
    return True


def inspect_photo(directory, pid, scan, damaged=None, *, review_only=False):
    saved = delivery.saved_results(directory, pid, damaged, review_only=review_only)
    # A cold review queue shouldn't decode the original of every finished photo.
    # Keep the saved lists for the position count, including previously held photos.
    # A take newer than the finished photo is still up for review, so its scan has to match.
    if review_only and (not saved["review"] or saved["after"] and not newer_hold(directory, saved)):
        return saved
    recorded = recorded_key(directory)
    if recorded is not None:
        check_source(recorded, scan_key(scan))
    elif damaged is not None:
        scan_key(scan)  # report unreadable input scans even when they have no results yet
    if recorded is None and (saved["after"] or saved["review"] or damaged):
        saved["unverified"] = True
    return saved


def web_problem(directory):
    """Check the standard Output Names export without following filenames supplied by a manifest."""
    pid = os.path.basename(directory)
    web = os.path.join(directory, "web")
    try:
        path = os.path.join(web, pid + ".json")
        if not stat.S_ISREG(os.stat(path, follow_symlinks=False).st_mode):
            return "invalid web manifest"
        with open(path, encoding="utf-8") as f:
            manifest = json.load(f)
        if not isinstance(manifest, dict) or manifest.get("id") != pid:
            return "invalid web manifest"
        images = {"before": manifest.get("before"), "after": manifest.get("after")}
        video = manifest.get("video")
        if video is not None:
            if not isinstance(video, dict) or video.get("src") != pid + "_video.mp4":
                return "invalid video entry"
            clip = os.stat(os.path.join(web, pid + "_video.mp4"), follow_symlinks=False)
            if not stat.S_ISREG(clip.st_mode) or not clip.st_size:
                return "missing or empty web video"
            images["poster"] = video.get("poster")
        for kind, name in images.items():
            if name not in [f"{pid}_{kind}.{ext}" for ext in ("avif", "webp", "jpg")]:
                return "invalid web manifest"
            if not delivery.readable_result(os.path.join(web, name)):
                return f"missing or unreadable web {kind}"
    except FileNotFoundError:
        return "missing web files"
    except (OSError, ValueError, RecursionError):
        return "unreadable web export"
    return ""


def newer_hold(directory, saved):
    """A held retake never supersedes a finished result automatically. The review queue asks which one to use."""
    if not saved["review"] or not saved["after"]:
        return False

    def modified(kind):
        return os.stat(os.path.join(directory, saved[kind][-1])).st_mtime_ns

    return modified("review") > modified("after")


def own_seeds(directory):
    """The seeds that only this photo's result was made with, as js/qa_gate.js marked its run: {"19.seed": [the batch's,
    its own]}. They come from the prompt inside the finished photo. One approved in the review queue has that workflow's
    prompt instead, so look at the held take it came from: the newest saved before it."""
    files = sorted((kind, counter, name) for kind, counter, name in delivery.result_files(directory, os.path.basename(directory)))
    after = [os.path.join(directory, name) for kind, _, name in files if kind == "after"][-1:]
    held = [os.path.join(directory, name) for kind, _, name in files if kind == "review"][::-1]
    try:
        if after:
            approved = os.stat(after[0]).st_mtime_ns
            held = [path for path in held if os.stat(path).st_mtime_ns <= approved]
        for path in after + held:
            with Image.open(path) as im:
                prompt = json.loads(im.info.get("prompt", "{}"))
            loader = next((n for n in prompt.values() if n.get("class_type") == "PhotoFinishLoadPhotoFromFolder"), None)
            if loader and loader["inputs"].get("only") not in ("review queue", "held for review"):
                seeds = (loader.get("_meta") or {}).get("photo_finish_seeds") or {}
                # A PNG can come from anywhere, and the editor puts these into the workflow: whole numbers for seeds only.
                return {key: pair for key, pair in seeds.items() if re.fullmatch(r"\w+\.(noise_)?seed", key)
                        and isinstance(pair, list) and [type(seed) for seed in pair] == [int, int]}
    except (*READ_ERRORS, AttributeError, KeyError, TypeError, RecursionError):
        pass  # someone else's metadata: the batch's own seed is as good as any
    return {}


def runs_needed(names, saved_at, start=0, seeds_at=lambda i: {}, seconds=1.0):
    """The photos Queue folder has to run, by index, and the seeds a retake left them. Without saved_at, every photo runs.
    Stops after about a second at `next`, so the button can count along and a closed page ends the check: resuming reads
    every finished photo and its scan."""
    found = {"total": len(names), "next": None, "runs": [], "retakes": [], "seeds": {}, "queued": 0, "finished": 0,
             "held": 0, "problems": 0}
    deadline = time.monotonic() + seconds
    for i in range(start, len(names)):
        if i > start and time.monotonic() >= deadline:
            found["next"] = i
            break
        try:
            if saved_at:
                _, directory, saved = saved_at(i)
                skip = delivery.batch_skip("not finished", saved, directory)
                if skip:
                    found["finished" if skip == "already finished" else "held"] += 1
                    continue
            seeds = seeds_at(i)
        except READ_ERRORS:  # a source mismatch too; Batch Status explains each one
            if saved_at:
                found["problems"] += 1
                continue
            seeds = {}  # every photo is asked for, and its own run will say what's wrong
        found["runs"].append(i)
        if saved_at and saved.get("retake"):
            found["retakes"].append(i)
        if seeds:
            found["seeds"][i] = seeds
    return found


def status_report(names, saved_at):
    """One primary state per input. Web coverage and legacy results are separate from those counts."""
    counts = dict(finished=0, held=0, retake=0, unprocessed=0, damaged=0, mismatched=0)
    missing_web = unverified = 0
    urgent, rows = [], []  # in a long list, the photos to do something about come first
    for index, name in enumerate(names):
        notes, damaged = [], []
        try:
            _, directory, saved = saved_at(index, damaged)
            skip = delivery.batch_skip("not finished", saved, directory)
            if skip == "already finished":
                state = "finished"
                if newer_hold(directory, saved):
                    notes.append("newer held take, existing approval kept")
                problem = web_problem(directory)
                if problem:
                    missing_web += 1
                    notes.append(problem)
            elif skip == "held for review":
                state = "held"
            elif saved.get("retake"):
                state = "retake"
                if saved["after"]:
                    notes.append("the finished photo stays until then")
            elif saved["review"] or damaged:
                state = "damaged"
                if saved["review"]:
                    damaged.append(saved["review"][-1])
            else:
                state = "unprocessed"
            if damaged:
                notes.append("unreadable " + ", ".join(sorted(damaged)))
            if saved.get("unverified"):
                unverified += 1
                notes.append("unverified source")
        except SourceConflict as error:
            state = "mismatched"
            notes.append(str(error))
        except READ_ERRORS as error:
            state = "damaged"
            file = getattr(error, "filename", None)
            notes.append("could not read " + (os.path.basename(file) if file else "scan or results"))
        counts[state] += 1
        detail = " — " + ", ".join(notes) if notes else ""
        label = {"held": "awaiting review", "retake": "marked for retake"}.get(state, state)
        (urgent if state in ("held", "retake", "damaged", "mismatched") else rows).append(f"[{index}] {name} — {label}{detail}")

    total = "1 photo" if len(names) == 1 else f"{len(names)} photos"
    lines = [f"{total}, {counts['finished']} finished, {counts['held']} awaiting review",
             f"{counts['unprocessed']} unprocessed, {counts['damaged']} damaged, {counts['mismatched']} mismatched",
             f"{missing_web} finished with missing or incomplete web exports",
             f"{unverified} with unverified sources"]
    if counts["retake"]:
        lines.insert(1, f"{counts['retake']} marked for retake. Press Queue folder in Example 07.")
    if counts["mismatched"] or unverified:
        lines.append("Check that the input and output folders belong to the same batch.")
    elif names and counts["unprocessed"] == len(names):
        lines.append("No results found. Check the batch output folder or run Example 07.")
    return "\n".join(lines + [""] + urgent + [""] * bool(urgent and rows) + rows)
