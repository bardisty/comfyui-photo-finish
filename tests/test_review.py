import json
import os
from pathlib import Path

import pytest
import torch
from PIL import Image

from photo_finish import batch, delivery, review


@pytest.fixture(name="batch")
def saved_batch(tmp_path):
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
        choices, total, *_ = review.candidates(tmp_path / folder, sources, root, saved_at)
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


@pytest.mark.parametrize("action", ["approve", "skip", "keep", "retake", "replace"])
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


def finish(save, pid, when):
    """A finished photo with other pixels than the held take beside it, and the file time given."""
    after = save(pid, "after")
    Image.new("RGB", (32, 32), "white").save(after)
    os.utime(after, (when, when))
    return after


def test_retake_of_a_finished_photo_waits_for_a_choice(batch):
    save, load = batch
    finish(save, "a", 100000)
    take = save("a")
    save("b")
    first, total = load()
    assert (first.filename, first.finished, first.position, total, first.remaining) == ("A.jpg", True, 1, 2, 2)
    save("a", "after", counter=2)  # approving saves the next _2_after, which is then the newest file
    os.utime(take, (100000, 100000))
    second, total = load()
    assert (second.filename, second.finished, total, second.remaining) == ("B.jpg", False, 2, 1)
    save("b", "after")
    assert load() == (None, 2)


def test_keeping_the_finished_photo_settles_only_that_take(batch):
    save, load = batch
    finish(save, "a", 100000)
    save("a")
    for pid in "bd":
        save(pid)
    load()[0].keep()
    current, total = load()
    assert (current.filename, total, current.remaining) == ("B.jpg", 3, 2)
    current.defer()  # the skip order lives in the same file, and must not forget the choice
    assert load()[0].filename == "D.jpg"
    assert load("other")[0].filename == "A.jpg"
    save("a", counter=2)
    newer, _ = load()
    assert (newer.filename, newer.finished) == ("A.jpg", True)
    newer.keep()
    assert [load()[0].filename, load()[1]] == ["D.jpg", 3]


def test_an_approved_take_is_no_retake_after_a_copy_resets_file_times(batch):
    save, load = batch
    os.utime(save("a", "after"), (100000, 100000))  # the same pixels as the take, but an older file
    save("a")
    assert load() == (None, 1)


def test_damaged_retake_leaves_the_photo_finished(batch):
    save, load = batch
    finish(save, "a", 100000)
    save("a").write_bytes(b"truncated")
    assert load(read=None) == (None, 1)


def test_only_a_retake_is_checked_against_its_scan(tmp_path):
    def photo(name, color):
        scan = tmp_path / name
        Image.new("RGB", (32, 32), color).save(scan)
        return scan

    directory = tmp_path / "out" / "a"
    batch.reserve_source(directory, "a", batch.read_scan(photo("first.png", "tan")))
    other = photo("a.png", "blue")
    for kind, when in (("after", 200000), ("review", 100000)):
        file = directory / f"a_2_{kind}_00001_.png"
        Image.new("RGB", (32, 32)).save(file)
        os.utime(file, (when, when))
    assert batch.inspect_photo(directory, "a", other, review_only=True)["after"]
    os.utime(file, (300000, 300000))
    with pytest.raises(batch.SourceConflict):
        batch.inspect_photo(directory, "a", other, review_only=True)


def wants_retake(tmp_path, name, folder="scans"):
    pid = name[0].lower()
    directory = tmp_path / "output" / pid
    return review.wants_retake(tmp_path / folder / name, tmp_path / "output", directory, delivery.saved_results(directory, pid))


def test_retake_hands_the_photo_back_to_the_batch(batch, tmp_path):
    save, load = batch
    for pid in "bde":
        save(pid)
    load()[0].defer()  # the skip order and the retakes share a file, and neither may forget the other
    second, _ = load()
    second.redo()
    current, total = load()
    assert (current.filename, current.position, total, current.remaining) == ("E.jpg", 3, 3, 2)
    current.defer()
    assert load()[0].filename == "B.jpg"
    assert wants_retake(tmp_path, "D.jpg") and not wants_retake(tmp_path, "B.jpg")
    assert not wants_retake(tmp_path, "D.jpg", folder="other") and not wants_retake(tmp_path, "A.jpg")
    saved = delivery.saved_results(tmp_path / "output/d", "d")
    assert delivery.batch_skip("not finished", saved, tmp_path / "output/d") == "held for review"
    assert delivery.batch_skip("not finished", dict(saved, retake=True), tmp_path / "output/d") is None

    save("b", "after")
    save("e", "after")
    *_, message = load(read=lambda path, with_details=False: path)
    assert message == ("Review complete. 2 approved, 1 marked for retake. "
                       "Press Queue folder in Example 07 to restore it again.")
    # The new take needs a decision of its own.
    save("d", counter=2)
    assert load()[0].filename == "D.jpg" and not wants_retake(tmp_path, "D.jpg")


def test_retake_of_a_finished_photo_ends_when_a_newer_result_is_saved(batch, tmp_path):
    save, load = batch
    finish(save, "a", 100000)
    save("a")
    load()[0].redo()
    assert load() == (None, 1) and wants_retake(tmp_path, "A.jpg")
    os.utime(save("a", "after", counter=2), (2**32, 2**32))  # auto-approved, so the take that was turned down is still the newest
    assert load() == (None, 1) and not wants_retake(tmp_path, "A.jpg")
