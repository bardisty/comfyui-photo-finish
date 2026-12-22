import json
from pathlib import Path

import pytest
import torch
from PIL import Image

from photo_finish import delivery, review


@pytest.fixture
def batch(tmp_path):
    """Repeat the same disk discovery on each call, with no in-memory queue to resume from."""
    root = tmp_path / "output"
    names = ("A.jpg", "B.jpg", "C.jpg", "D.jpg", "E.jpg")

    def save(pid, kind="review", counter=1):
        directory = root / pid
        directory.mkdir(parents=True, exist_ok=True)
        file = directory / f"{pid}_2_{kind}_{counter:05}_.png"
        Image.new("RGB", (32, 32), "tan").save(file)
        return file

    def load(folder="scans", sources=names, read=None):
        ids = delivery.batch_photo_names(sources)

        def saved_at(i):
            pid = delivery.photo_slug(ids[i])
            return pid, root / pid, delivery.saved_results(root / pid, pid)

        if read:
            return review.next_review(tmp_path / folder, sources, root, saved_at, read)
        choices, total, _ = review.candidates(tmp_path / folder, sources, root, saved_at)
        return (choices[0] if choices else None), total

    return save, load


def test_queue_uses_newest_take_and_counts_only_photos_ever_held(batch):
    save, load = batch
    assert load() == (None, 0)
    save("a", "after")
    newest = save("b", counter=4)
    save("b", counter=3)
    save("d")
    first, total = load()
    assert (first.index, first.filename, first.position, total, first.remaining) == (1, "B.jpg", 1, 2, 2)
    assert Path(first.take) == newest
    save("b", "after")
    second, total = load()
    assert (second.filename, second.position, total, second.remaining) == ("D.jpg", 2, 2, 1)
    save("d", "after")
    assert load() == (None, 2)
    # A newly held take appears even after a completed pass.
    save("e")
    assert load()[0].filename == "E.jpg"


def test_skipped_photos_resume_in_order_and_never_count_as_an_approval(batch):
    save, load = batch
    for pid in "bde":
        save(pid)
    first, _ = load()
    first.defer()
    assert load("other")[0].filename == "B.jpg"
    assert "B.jpg" not in Path(first.order_path).read_text()
    for name in ("D.jpg", "E.jpg", "B.jpg"):
        take, total = load()
        assert take.filename == name and total == take.remaining == 3
        take.defer()
    assert load()[0].filename == "D.jpg"
    save("d", "after")
    assert load()[0].filename == "E.jpg"
    save("e", "after")
    last, _ = load()
    assert last.filename == "B.jpg" and last.remaining == 1
    last.defer()
    assert load()[0] == last


def test_skip_is_scoped_to_take_and_survives_filename_collisions(batch):
    save, load = batch
    photos = ("Family.jpg", "Family.png")
    a, b = delivery.batch_photo_names(photos)
    save(a)
    save(b)
    first, _ = load(sources=photos)
    first.defer()
    assert load(sources=("Another.jpg", *photos))[0].filename == "Family.png"
    new = save(a, counter=2)
    current, _ = load(sources=photos)
    assert Path(current.take) == new and current.token != first.token


def test_missing_or_corrupt_order_does_not_hide_photos(batch):
    save, load = batch
    save("b")
    save("c")
    current, _ = load()
    path = Path(current.order_path)
    for text in ("[", "null", "{}", '[{}, "unknown"]'):
        path.write_text(text)
        assert load()[0] == current


def test_failed_skip_leaves_old_order_intact(batch, monkeypatch):
    save, load = batch
    save("b")
    save("d")
    load()[0].defer()
    current, _ = load()
    folder = Path(current.order_path).parent
    before = set(folder.iterdir())

    def fail(*args):
        raise OSError("write failed")

    monkeypatch.setattr(review.os, "replace", fail)
    with pytest.raises(OSError, match="write failed"):
        current.defer()
    assert set(folder.iterdir()) == before and load()[0] == current


@pytest.mark.parametrize("action", ["approve", "skip", "replace"])
def test_decision_never_follows_a_changed_take_scan_or_batch(batch, action):
    save, load = batch
    save("b")
    save("d")
    current, _ = load()
    key = current.key("image", "scan")
    raw = json.dumps(dict(action=action, review=key, replacement="other.png"))
    assert review.decision(raw, key) == (action, "other.png" if action == "replace" else "")
    for wrong in (current.key("image", "crop"), current.key("new", "scan"), load("other")[0].key("image", "scan")):
        assert review.decision(raw, wrong) == ("", "")
    save("b", counter=2)
    assert review.decision(raw, load()[0].key("image", "scan")) == ("", "")
    save("b", "after")
    assert review.decision(raw, load()[0].key("image", "scan")) == ("", "")
    for invalid in (key, "{", "[]", '{"override":"old.png"}', json.dumps(dict(action="replace", review=key))):
        assert review.decision(invalid, key) == ("", "")


def test_incomplete_after_never_finishes_a_review(batch):
    save, load = batch
    save("a")
    after = save("a", "after")
    data = after.read_bytes()
    assert load() == (None, 1)
    for invalid in (b"", b"not a photo", data[:len(data) // 2]):
        after.write_bytes(invalid)
        assert load()[0].filename == "A.jpg"
    after.unlink()
    after.mkdir()
    assert load()[0].filename == "A.jpg"
    after.rmdir()
    after.write_bytes(data)
    assert load() == (None, 1)


def test_review_checks_every_pixel_and_the_text_on_the_same_take(batch):
    save, load = batch
    save("a")
    current, _ = load()
    image = torch.full((1, 256, 256, 3), 0.49)
    edited = image.clone()
    edited[0, 0, 0] = 0
    assert delivery.qa_key(image) != delivery.qa_key(edited)
    assert delivery.qa_key(image, "first") != delivery.qa_key(image, "changed")
    key = current.key(delivery.saved_image_key(image), "scan", "first")
    assert current.key(delivery.saved_image_key(edited), "scan", "first") != key
    assert current.key(delivery.saved_image_key(image), "scan", "changed") != key


def test_queue_defers_damaged_pairs_without_falling_back_or_finishing(batch, tmp_path):
    save, load = batch
    scans = tmp_path / "scans"
    scans.mkdir()
    for pid in "abc":
        Image.new("RGB", (32, 32)).save(scans / (pid.upper() + ".jpg"))
        save(pid)
    broken = save("a", counter=2)
    broken.write_bytes(b"truncated")
    (scans / "B.jpg").write_bytes(b"")

    def read(path, with_details=False):
        with Image.open(path) as image:
            image.load()
        return path

    item, scan, take, message = load(read=read)
    assert not message
    assert (item.filename, item.position, item.total, item.remaining) == ("C.jpg", 3, 3, 1)
    assert Path(scan).name == "C.jpg" and Path(take).name.startswith("c_2_review")
    assert broken.name in item.warning and "B.jpg" in item.warning
    save("c", "after")
    assert load(read=read) == (None, None, None, "Review paused. " + item.warning)
    save("a", counter=2)
    assert load(read=read)[0].filename == "A.jpg"


def test_unreadable_image_based_name_does_not_block_the_queue(tmp_path):
    def damaged_scan(index):
        raise OSError("bad scan")

    item, _, _, message = review.next_review(tmp_path, ("!!!.jpg",), tmp_path, damaged_scan, None)
    assert item is None and message.startswith("Review paused.") and "!!!.jpg" in message


def test_newer_held_retake_keeps_approval_but_warns(batch):
    import os

    save, load = batch
    after = save("a", "after")
    os.utime(after, (100000, 100000))
    save("a")
    current, _, _, message = load(read=lambda *args: pytest.fail("already approved"))
    assert current is None
    assert "Newer held takes for A.jpg" in message
    save("b")
    current, *_ = load(read=lambda *args, **kwargs: None)
    assert current.filename == "B.jpg" and "Newer held takes for A.jpg" in current.warning
