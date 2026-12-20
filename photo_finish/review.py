"""Queue of saved takes. The photos on disk decide what still needs approval.

Only Skip for now needs extra state. Keep its order beside the batch, scoped to
the input folder, without putting filenames or absolute paths in the file.
"""
import hashlib
import json
import os
import tempfile
from dataclasses import dataclass, field


MODE = "review queue"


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


def next_review(folder, names, output_dir, saved_at):
    """Return (next take, total ever held). Keep each photo's number stable as items finish.

    saved_at uses the loader's usual naming rules. Most folders need no image
    decoding until we know which single pair to load.
    """
    path = os.path.normcase(os.path.abspath(folder))
    order_path = os.path.join(output_dir, f".photo-finish-review-{_id(path)[:16]}.json")
    try:
        with open(order_path, encoding="utf-8") as f:
            order = json.load(f)
    except (FileNotFoundError, ValueError, RecursionError):
        order = []

    total = 0
    pending = {}
    for i, name in enumerate(names):
        _, directory, saved = saved_at(i)
        if not saved["review"]:
            continue
        total += 1
        if saved["after"]:
            continue
        take = os.path.join(directory, saved["review"][-1])
        token = _id(path, name, take, os.stat(take).st_mtime_ns)
        pending[token] = (i, name, total, take)
    if not pending:
        return None, total

    # First visit the unskipped photos in name order, then the skipped ones in FIFO order.
    deferred = [k for k in order if isinstance(k, str) and k in pending] if isinstance(order, list) else []
    waiting = set(deferred)
    token = next((k for k in pending if k not in waiting), None) or deferred[0]
    i, name, position, take = pending[token]
    return Review(i, name, position, total, len(pending), take, token, order_path, deferred), total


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
