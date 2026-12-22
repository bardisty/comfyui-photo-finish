import os

import pytest
from PIL import Image

from photo_finish import batch, delivery, review


def scan(path, color):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (32, 32), color).save(path)
    return path


def test_only_direct_batch_pairs_register_a_source():
    prompt = {"2": {"class_type": "PhotoFinishLoadPhotoFromFolder"},
              "3": {"inputs": {"image": ["2", 0], "photo_name": ["2", 1]}}}
    assert batch.from_loader(prompt, 3)
    for name in ("example", ["1", 1], ["2", 2]):
        prompt["3"]["inputs"]["photo_name"] = name
        assert not batch.from_loader(prompt, "3")
    prompt["3"]["inputs"]["photo_name"] = ["2", 1]
    prompt["3"]["inputs"]["image"] = ["2", 7]  # the verified crop is not the source
    assert not batch.from_loader(prompt, "3")
    assert not batch.from_loader(None, "3")


@pytest.mark.parametrize("kind", ["after", "review"])
def test_same_filename_different_albums_cannot_claim_each_others_results(tmp_path, kind):
    a = scan(tmp_path / "first" / "001.png", "red")
    b = scan(tmp_path / "second" / "001.png", "blue")
    directory = tmp_path / "out" / "001"
    assert batch.reserve_source(directory, "001", batch.read_scan(a))
    result = scan(directory / f"001_2_{kind}_00001_.png", "white")
    marker = directory / batch.SOURCE
    key = marker.read_text()
    assert key.strip() == batch.scan_key(a) and len(key.strip()) == 64
    assert batch.inspect_photo(directory, "001", a)[kind] == [result.name]
    with pytest.raises(batch.SourceConflict, match="source mismatch"):
        batch.inspect_photo(directory, "001", b)
    with pytest.raises(batch.SourceConflict):
        batch.reserve_source(directory, "001", batch.read_scan(b))
    assert marker.read_text() == key
    assert batch.reserve_source(directory, "001", batch.read_scan(a))
    # A copy in another folder is still the same scan, even with another encoding.
    copied = scan(tmp_path / "copy" / "001.tiff", "red")
    assert batch.inspect_photo(directory, "001", copied)[kind] == [result.name]


def test_in_place_rescan_and_16_bit_detail(tmp_path):
    path = tmp_path / "a.png"
    Image.new("I;16", (12, 12), 12000).save(path)
    digest = batch.scan_key(path)
    edited = tmp_path / "edited.png"
    Image.new("I;16", (12, 12), 12001).save(edited)
    os.replace(edited, path)
    assert digest != batch.scan_key(path)


def test_legacy_results_are_available_but_never_assigned_to_an_unverified_scan(tmp_path):
    source = scan(tmp_path / "a.png", "red")
    directory = tmp_path / "out" / "a"
    scan(directory / "a_2_review_00001_.png", "blue")
    assert not batch.reserve_source(directory, "a", batch.read_scan(source))
    assert not (directory / batch.SOURCE).exists()
    saved = batch.inspect_photo(directory, "a", source)
    assert saved["unverified"] and delivery.batch_skip("not finished", saved, directory) == "held for review"


def test_invalid_marker_is_never_treated_as_legacy_or_overwritten(tmp_path):
    source = scan(tmp_path / "a.png", "red")
    marker = tmp_path / batch.SOURCE
    marker.write_text("broken")
    with pytest.raises(batch.SourceConflict, match="invalid source"):
        batch.inspect_photo(tmp_path, "a", source)
    with pytest.raises(batch.SourceConflict):
        batch.reserve_source(tmp_path, "a", batch.read_scan(source))
    assert marker.read_text() == "broken"


def test_queue_skips_mismatches_without_counting_them_as_approved(tmp_path):
    root = tmp_path / "out"
    scans = tmp_path / "scans"
    for name in ("a", "b"):
        f = scan(scans / (name + ".png"), "red")
        batch.reserve_source(root / name, name, batch.read_scan(f))
        scan(root / name / f"{name}_2_review_00001_.png", "white")
    scan(scans / "a.png", "blue")

    def saved_at(i):
        pid = "ab"[i]
        return pid, root / pid, batch.inspect_photo(root / pid, pid, scans / f"{pid}.png")

    def next_item():
        return review.next_review(scans, ("a.png", "b.png"), root, saved_at, batch.read_scan)

    item = next_item()[0]
    assert item.filename == "b.png" and "a.png (source mismatch)" in item.warning
    scan(root / "b" / "b_2_after_00001_.png", "white")
    assert next_item()[-1].startswith("Review paused. Skipped a.png (source mismatch)")


def test_output_cache_rechecks_removed_and_replaced_markers(tmp_path):
    guard = batch.OutputGuard()
    dest = tmp_path / "out" / "a"
    original = batch.read_scan(scan(tmp_path / "a.png", "red"))
    token = guard.fingerprint()
    assert batch.reserve_source(dest, "a", original, guard)
    assert guard.fingerprint() == token  # ordinary gate replays need no duplicate saves
    marker = dest / batch.SOURCE
    marker.unlink()
    fresh = guard.fingerprint()
    assert fresh != token
    assert batch.reserve_source(dest, "a", original, guard)
    marker.write_text("b" * 64)
    assert guard.fingerprint() != fresh
    with pytest.raises(batch.SourceConflict, match="source mismatch"):
        batch.reserve_source(dest, "a", original, guard)


def test_output_cache_never_reuses_a_key_after_forgetting_a_directory(tmp_path):
    guard = batch.OutputGuard()
    first = guard.fingerprint()
    for i in range(20):
        dest = tmp_path / str(i)
        scan(dest / f"{i}_2_after.png", "red")
        guard.remember(dest, None)
    assert guard.fingerprint() != first
    token = guard.fingerprint()
    (dest / batch.SOURCE).write_text("a" * 64)
    assert guard.fingerprint() != token


@pytest.mark.parametrize("ending", [b"", b"\n", b"\r\n", b"\r", b" ", b"\n\n", b"\r\njunk"])
def test_source_line_endings(tmp_path, ending):
    (tmp_path / batch.SOURCE).write_bytes(b"a" * 64 + ending)
    if ending in (b"", b"\n", b"\r\n"):
        assert batch.recorded_key(tmp_path) == "a" * 64
    else:
        with pytest.raises(batch.SourceConflict, match="invalid source"):
            batch.recorded_key(tmp_path)


@pytest.mark.parametrize("failure", ["write", "close"])
def test_failed_marker_write_can_be_retried(tmp_path, monkeypatch, failure):
    image = batch.read_scan(scan(tmp_path / "a.png", "red"))
    directory = tmp_path / "out" / "a"
    marker = directory / batch.SOURCE

    class FullDisk:
        def __init__(self, *args, **kwargs):
            self.file = open(*args, **kwargs)

        def __enter__(self):
            return self

        def write(self, value):
            assert not marker.exists()
            self.file.write(value[:4])
            if failure == "write":
                raise OSError("disk full")

        def __exit__(self, *args):
            self.file.close()
            if failure == "close":
                raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(batch, "open", FullDisk, raising=False)
        with pytest.raises(OSError, match="disk full"):
            batch.reserve_source(directory, "a", image)
    assert not list(directory.iterdir())
    assert batch.reserve_source(directory, "a", image)
    assert batch.recorded_key(directory) == batch.source_key(image)


def test_competing_claim_is_never_overwritten(tmp_path, monkeypatch):
    image = batch.read_scan(scan(tmp_path / "a.png", "red"))
    directory = tmp_path / "out" / "a"
    marker = directory / batch.SOURCE
    publish = os.rename if os.name == "nt" else os.link

    def race(src, dst):
        marker.write_bytes(b"b" * 64)
        publish(src, dst)

    monkeypatch.setattr(os, publish.__name__, race)
    with pytest.raises(batch.SourceConflict, match="source mismatch"):
        batch.reserve_source(directory, "a", image)
    assert list(directory.iterdir()) == [marker]
    assert batch.recorded_key(directory) == "b" * 64


def test_cold_review_queue_checks_only_pending_scans(tmp_path, monkeypatch):
    root = tmp_path / "out"
    names = ["a.png", "b.png", "c.png", "d.png"]
    for name in names:
        pid = name[0]
        path = scan(tmp_path / name, "red")
        batch.reserve_source(root / pid, pid, batch.read_scan(path))
        if pid in "ab":
            scan(root / pid / f"{pid}_2_after_00001_.png", "white")
        if pid in "bc":
            held = scan(root / pid / f"{pid}_2_review_00001_.png", "gray")
            os.utime(held, (100000, 100000))  # b was approved after this take was held

    checked, decoded = [], []
    scan_key = batch.scan_key
    readable = delivery.readable_result

    def track_result(path, info):
        decoded.append(os.path.basename(path))
        return readable(path, info)

    def track(path):
        checked.append(path.name)
        return scan_key(path)

    def saved_at(i):
        pid = names[i][0]
        return pid, root / pid, batch.inspect_photo(root / pid, pid, tmp_path / names[i], review_only=True)

    monkeypatch.setattr(batch, "scan_key", track)
    monkeypatch.setattr(delivery, "readable_result", track_result)
    choices, total, *_ = review.candidates(tmp_path, names, root, saved_at)
    assert checked == ["c.png"]
    assert decoded == ["b_2_after_00001_.png"]
    assert total == 2 and [c.filename for c in choices] == ["c.png"]
    # Batch Status still verifies the entire album, including completed photos.
    scan(tmp_path / "a.png", "blue")
    with pytest.raises(batch.SourceConflict):
        batch.inspect_photo(root / "a", "a", tmp_path / "a.png", damaged=[])
