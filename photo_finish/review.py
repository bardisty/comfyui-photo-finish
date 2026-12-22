"""Queue of saved takes. The photos on disk decide what still needs approval.

Only three choices need extra state: Skip for now, Mark for retake, and keeping a
finished photo over a newer take. Keep them in one list beside the batch, scoped to
the input folder, without putting filenames or absolute paths in the file.
"""
import hashlib
import json
import os
import tempfile
from dataclasses import dataclass, field

from . import batch, delivery


MODE = "review queue"
# Before the token of a take that was turned down. A bare token is a skipped take.
KEPT = "keep:"  # the finished photo stays
RETAKE = "retake:"  # the next batch run makes a new take


def _names(items):
    return ", ".join(items[:3]) + (f" and {len(items) - 3} more" if len(items) > 3 else "")


@dataclass
class Problems:
    unreadable: list = field(default_factory=list)
    conflicts: list = field(default_factory=list)

    def warning(self):
        lines = []
        if self.conflicts:
            lines.append(f"Skipped {_names(self.conflicts)}. Check the batch input and output folders.")
        if self.unreadable:
            lines.append(f"Could not read {_names(self.unreadable)}. Check the files and press Run to retry.")
        return " ".join(lines)


def _id(*parts):
    return hashlib.sha256(json.dumps(parts).encode("ascii")).hexdigest()


def _token(path, name, take):
    return _id(path, name, take, os.stat(take).st_mtime_ns)


def _order(folder, output_dir):
    """The folder as the tokens spell it, the list's path and its entries."""
    path = os.path.normcase(os.path.abspath(folder))
    order_path = os.path.join(output_dir, f".photo-finish-review-{_id(path)[:16]}.json")
    try:
        with open(order_path, encoding="utf-8") as f:
            order = json.load(f)
    except (FileNotFoundError, ValueError, RecursionError):
        order = []
    return path, order_path, [k for k in order if isinstance(k, str)] if isinstance(order, list) else []


def wants_retake(scan, output_dir, directory, saved):
    """The newest held take was marked for retake, and no approved photo has replaced it since."""
    if not saved["review"] or saved["after"] and not batch.newer_hold(directory, saved):
        return False
    folder, name = os.path.split(scan)
    path, _, order = _order(folder, output_dir)
    return RETAKE + _token(path, name, os.path.join(directory, saved["review"][-1])) in order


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
    settled: list = field(default_factory=list)  # entries for takes that were turned down
    finished: bool = False  # the photo is already finished, and this take is newer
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
        self._save([k for k in self.deferred if k != self.token] + [self.token] + self.settled)

    # A later take has another token, so the queue offers that one.
    def keep(self):
        """Stay with the finished photo."""
        self._save(self.deferred + self.settled + [KEPT + self.token])

    def redo(self):
        """Have the batch restore this photo again."""
        self._save(self.deferred + self.settled + [RETAKE + self.token])

    def _save(self, order):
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
    path, order_path, order = _order(folder, output_dir)
    total = 0
    pending, settled = {}, []
    problems = Problems()
    for i, name in enumerate(names):
        try:
            _, directory, saved = saved_at(i)  # image-based photo names can require a scan here
            if not saved["review"]:
                continue
            total += 1
            finished = bool(saved["after"])
            if finished and not batch.newer_hold(directory, saved):
                continue
            take = os.path.join(directory, saved["review"][-1])
            token = _token(path, name, take)
            if finished and KEPT + token in order:
                settled.append(KEPT + token)
                continue
            if RETAKE + token in order:
                settled.append(RETAKE + token)
                continue
            if finished and not delivery.readable_result(take):
                continue  # a damaged new take leaves the photo finished, with nothing to decide
            if finished and batch.scan_key(take) == batch.scan_key(os.path.join(directory, saved["after"][-1])):
                continue  # the take that was approved: copying a batch can make it the newer file
        except batch.SourceConflict as error:
            problems.conflicts.append(f"{name} ({error})")
            continue
        except batch.READ_ERRORS:
            problems.unreadable.append(name)
            continue
        pending[token] = (i, name, total, take, saved.get("unverified", False), finished)

    # First visit the unskipped photos in name order, then the skipped ones in FIFO order.
    deferred = [k for k in order if k in pending]
    waiting = set(deferred)
    tokens = [k for k in pending if k not in waiting] + list(dict.fromkeys(deferred))
    choices = []
    for token in tokens:
        i, name, position, take, unverified, finished = pending[token]
        choices.append(Review(i, name, position, total, len(pending), take, token, order_path, deferred, settled,
                              finished, unverified=unverified))
    return choices, total, sum(k.startswith(RETAKE) for k in settled), problems


def next_review(folder, names, output_dir, saved_at, read):
    """An unreadable pair stays pending. Never substitute a previous take or approve it."""
    choices, total, retakes, problems = candidates(folder, names, output_dir, saved_at)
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
    elif retakes:
        approved = f"{total - retakes} approved, " if total > retakes else ""
        message = (f"Review complete. {approved}{retakes} marked for retake. "
                   f"Press Queue folder in Example 07 to restore {'it' if retakes == 1 else 'them'} again.")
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
    if action in ("approve", "skip", "keep", "retake"):
        return action, ""
    replacement = request.get("replacement")
    if action == "replace" and isinstance(replacement, str) and replacement:
        return action, replacement
    return "", ""
