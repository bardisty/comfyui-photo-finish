"""Queue of saved takes. The photos on disk decide what still needs approval.

Only Skip for now needs extra state. Keep its order beside the batch, scoped to
the input folder, without putting filenames or absolute paths in the file.
"""
import hashlib
import json
import os
import tempfile
from dataclasses import dataclass, field

from . import batch


MODE = "review queue"


def _names(items):
    return ", ".join(items[:3]) + (f" and {len(items) - 3} more" if len(items) > 3 else "")


@dataclass
class Problems:
    unreadable: list = field(default_factory=list)
    conflicts: list = field(default_factory=list)
    retakes: list = field(default_factory=list)

    def warning(self):
        lines = []
        if self.conflicts:
            lines.append(f"Skipped {_names(self.conflicts)}. Check the batch input and output folders.")
        if self.unreadable:
            lines.append(f"Could not read {_names(self.unreadable)}. Check the files and press Run to retry.")
        if self.retakes:
            lines.append(f"Newer held takes for {_names(self.retakes)}. Move the existing _2_after files aside to review them.")
        return " ".join(lines)


def _id(*parts):
    return hashlib.sha256(json.dumps(parts).encode("ascii")).hexdigest()


@dataclass
class Review:
    index: int
    filename: str
    position: int
    total: int
    remaining: int
    take: str
    token: str
    order_path: str
    deferred: list
    reasons: list = field(default_factory=list)
    crop_key: str | None = None
    warning: str = ""
    unverified: bool = False

    def key(self, image_key, original_key, text=None):
        # Even identical scans and results from two different files need separate decisions.
        return _id(self.token, image_key, original_key, text or "")

    def defer(self):
        """Rotate this take to the back. Ignore entries already approved, replaced or removed."""
        if self.remaining <= 1:
            return
        order = [k for k in self.deferred if k != self.token] + [self.token]
        folder = os.path.dirname(self.order_path)
        temp = tempfile.NamedTemporaryFile("w", dir=folder, encoding="utf-8", delete=False)
        try:
            with temp as f:
                json.dump(order, f)
            os.replace(temp.name, self.order_path)
        finally:
            if os.path.exists(temp.name):
                os.unlink(temp.name)


def candidates(folder, names, output_dir, saved_at):
    """Keep each photo's number stable as items finish. Load pairs only as needed."""
    path = os.path.normcase(os.path.abspath(folder))
    order_path = os.path.join(output_dir, f".photo-finish-review-{_id(path)[:16]}.json")
    try:
        with open(order_path, encoding="utf-8") as f:
            order = json.load(f)
    except (FileNotFoundError, ValueError, RecursionError):
        order = []

    total = 0
    pending = {}
    problems = Problems()
    for i, name in enumerate(names):
        try:
            _, directory, saved = saved_at(i)  # image-based photo names can require a scan here
            if not saved["review"]:
                continue
            total += 1
            if saved["after"]:
                if batch.newer_hold(directory, saved):
                    problems.retakes.append(name)
                continue
            take = os.path.join(directory, saved["review"][-1])
            token = _id(path, name, take, os.stat(take).st_mtime_ns)
        except batch.SourceConflict as error:
            problems.conflicts.append(f"{name} ({error})")
            continue
        except batch.READ_ERRORS:
            problems.unreadable.append(name)
            continue
        pending[token] = (i, name, total, take, saved.get("unverified", False))

    # First visit the unskipped photos in name order, then the skipped ones in FIFO order.
    deferred = [k for k in order if isinstance(k, str) and k in pending] if isinstance(order, list) else []
    waiting = set(deferred)
    tokens = [k for k in pending if k not in waiting] + list(dict.fromkeys(deferred))
    choices = []
    for token in tokens:
        i, name, position, take, unverified = pending[token]
        choices.append(Review(i, name, position, total, len(pending), take, token, order_path, deferred,
                              unverified=unverified))
    return choices, total, problems


def next_review(folder, names, output_dir, saved_at, read):
    """An unreadable pair stays pending. Never substitute a previous take or approve it."""
    choices, total, problems = candidates(folder, names, output_dir, saved_at)
    for skipped, review in enumerate(choices):
        try:
            filename = review.filename
            image = read(os.path.join(folder, filename))
            filename = os.path.basename(review.take)
            take = read(review.take, with_details=True)
        except batch.READ_ERRORS:
            problems.unreadable.append(filename)
            continue
        review.remaining -= skipped
        review.warning = problems.warning()
        return review, image, take, ""

    if problems.conflicts or problems.unreadable:
        message = "Review paused."
    elif not total:
        message = "No held photos found. Check the batch output folder."
    else:
        message = "Review complete. One photo approved." if total == 1 else f"Review complete. All {total} approved."
    if warning := problems.warning():
        message += " " + warning
    return None, None, None, message


def decision(approval, key):
    """Queue actions are one-shot requests for the exact pair shown in the panel."""
    try:
        request = json.loads(approval) if approval else {}
    except (ValueError, RecursionError):
        return "", ""
    if not isinstance(request, dict) or request.get("review") != key:
        return "", ""
    action = request.get("action")
    if action in ("approve", "skip"):
        return action, ""
    replacement = request.get("replacement")
    if action == "replace" and isinstance(replacement, str) and replacement:
        return action, replacement
    return "", ""
