import os
import time

import pytest
from PIL import Image
from hypothesis import given, strategies as st

from photo_finish import delivery

EVERY, NOT_FINISHED, HELD = delivery.BATCH_ONLY


def touch(folder, *names):
    os.makedirs(folder, exist_ok=True)
    for n in names:
        Image.new("RGB", (2, 2)).save(os.path.join(folder, n), format="PNG")
        time.sleep(0.01)   # distinct mtimes, newest last


@pytest.fixture
def batch(tmp_path):
    """A shoebox after one interrupted run: one finished photo, one held twice, one never reached."""
    root = tmp_path / "photo_finish" / "shoebox"
    touch(root / "knowles", "knowles_1_before_00001_.png", "knowles_2_after_00001_.png", "knowles_2_after_00002_.png")
    touch(root / "wallin-family-1907", "wallin-family-1907_1_before_00001_.png",
          "wallin-family-1907_2_review_00001_.png", "wallin-family-1907_2_review_00002_.png")
    touch(root / "wallin-family-1907" / "work", "wallin-family-1907_fibo_00001_.png")
    return root


def status(root, stem):
    pid = delivery.photo_slug(stem)
    return delivery.saved_results(os.path.join(root, pid), pid)


def test_saved_results_sorts_by_the_save_counter(batch):
    assert status(batch, "Knowles") == {"after": ["knowles_2_after_00001_.png", "knowles_2_after_00002_.png"], "review": []}
    held = status(batch, "wallin_family_1907")
    assert held == {"after": [], "review": ["wallin-family-1907_2_review_00001_.png", "wallin-family-1907_2_review_00002_.png"]}
    assert status(batch, "two_women") == {"after": [], "review": []}


def test_the_counter_beats_the_file_time(tmp_path):
    # a later save can have an older mtime (copied back from a backup); the counter decides which take is newest
    touch(tmp_path, "p_2_review_00010_.png", "p_2_review_00009_.png", "p_2_review_00002_.webp")
    assert delivery.saved_results(str(tmp_path), "p")["review"][-1] == "p_2_review_00010_.png"


def test_only_this_photos_after_and_review_count(tmp_path):
    touch(tmp_path, "p_2_after_00001_.PNG", "p_2_after.jpg", "p_2_after_00003.webp",   # other save nodes' suffixes
          "p_1_before_00001_.png", "p_2_after_00001_.txt", "p-2_2_after_00001_.png", "notp_2_review_00001_.png",
          "p_2_afterwards_00001_.png", "p_3_video_frame_00001_.png")
    assert delivery.saved_results(str(tmp_path), "p") == {
        "after": ["p_2_after.jpg", "p_2_after_00001_.PNG", "p_2_after_00003.webp"], "review": []}


def skip(root, stem, only):
    return delivery.batch_skip(only, status(root, stem), root / delivery.photo_slug(stem))


def test_each_mode_skips_the_right_photos(batch):
    photos = ("knowles", "wallin_family_1907", "two_women")
    assert [skip(batch, p, EVERY) for p in photos] == [None, None, None]
    assert [skip(batch, p, NOT_FINISHED) for p in photos] == ["already finished", "held for review", None]
    assert [skip(batch, p, HELD) for p in photos] == ["already finished", None, "not held for review"]


@pytest.mark.parametrize("damage", [b"", b"not an image", None])
def test_resume_retries_a_damaged_newest_take_even_with_an_older_take(batch, damage):
    stem = "wallin-family-1907"
    newest = batch / stem / f"{stem}_2_review_00002_.png"
    intact = newest.read_bytes()
    newest.write_bytes(damage if damage is not None else intact[:45])  # PNG header without complete pixels
    assert skip(batch, stem, NOT_FINISHED) is None
    assert status(batch, stem)["review"][-1] == newest.name  # review must never silently use the older take
    newest.write_bytes(intact)
    assert skip(batch, stem, NOT_FINISHED) == "held for review"


def test_finished_photo_wins_over_a_damaged_take(batch):
    (batch / "knowles" / "knowles_2_review_00003_.png").write_bytes(b"")
    assert skip(batch, "knowles", NOT_FINISHED) == "already finished"


def test_a_held_photo_approved_later_counts_as_finished(batch):
    touch(batch / "wallin-family-1907", "wallin-family-1907_2_after_00001_.png")
    for mode in (HELD, NOT_FINISHED):
        assert skip(batch, "wallin_family_1907", mode) == "already finished"


def test_colliding_photos_resume_and_review_separately(batch):
    # Neither photo can safely claim results from the old shared folder.
    touch(batch / "family", "family_2_after_00001_.png")
    a, b = delivery.batch_photo_names(("Family.jpg", "family.png"))
    assert a != b and a.startswith("family-") and b.startswith("family-")
    touch(batch / a, f"{a}_2_review_00001_.png")
    assert skip(batch, b, NOT_FINISHED) is None
    assert skip(batch, b, HELD) == "not held for review"
    touch(batch / b, f"{b}_2_after_00001_.png")
    assert skip(batch, a, HELD) is None
    assert skip(batch, b, HELD) == "already finished"


def test_batch_names_are_stable_and_only_disambiguate_collisions():
    names = ("José 1952.jpg", "jose_1952.png", "A" * 60 + "1.jpg", "A" * 60 + "2.jpg",
             "!!!.jpg", "写真.png", "Scan.jpg", "Scan.png", "SCAN.JPG")
    resolved = delivery.batch_photo_names(names)
    assert len(set(resolved)) == len(names)
    assert all(n and n == delivery.photo_slug(n) for n in resolved)
    assert delivery.batch_photo_names(("Other name.png",) + names[::-1]) == ("Other name",) + resolved[::-1]
    assert delivery.batch_photo_names(("José 1952.jpg", "写真.png")) == ("José 1952", "写真")


def test_generated_batch_name_cannot_take_another_photos_folder():
    pair = ("Family.jpg", "family.png")
    reserved, _ = delivery.batch_photo_names(pair)
    a, b, c = delivery.batch_photo_names(pair + (reserved + ".tiff",))
    assert c == reserved and len({a, b, c}) == 3
    # An image-based fallback could itself be the name of another photo.
    a, b = delivery.batch_photo_names(("!!!.jpg", "photo-1234abcd.png"))
    assert delivery.photo_slug(a) and a != b == "photo-1234abcd"


def test_accented_and_spaced_names_match_output_names(batch):
    touch(batch / "jose-et-chloe-1952", "jose-et-chloe-1952_2_review_00001_.png")
    for stem in ("José et Chloé 1952", "jose_et_chloe_1952", "  JOSÉ-ET-CHLOÉ  (1952) "):
        assert skip(batch, stem, HELD) is None


def test_a_name_with_no_letters_or_digits_has_no_slug():
    # Output Names falls back to a code from the image, so the loader has to read the image for these
    assert delivery.photo_slug("___") == delivery.photo_slug("!!!") == delivery.photo_slug("") == ""


@given(st.text(max_size=80))
def test_a_slug_is_safe_as_a_folder_and_never_matches_another_photos_files(name):
    slug = delivery.photo_slug(name)
    assert len(slug) <= 60 and all(c.isascii() and (c.isalnum() or c == "-") for c in slug)
    assert slug == slug.lower() and not slug.startswith("-")
    assert "_" not in slug   # so <slug>_2_after can't be read as another photo's name


def test_output_subfolder_matches_output_names_rules():
    assert delivery.output_subfolder("photo_finish_examples/shoebox", "x") == "photo_finish_examples/shoebox"
    assert delivery.output_subfolder(" ./a//b/ ", "x") == "a/b"
    assert delivery.output_subfolder("", "x") == delivery.output_subfolder("  ", "x") == "photo_finish"
    assert delivery.output_subfolder("a\\b", "x") == "a/b"
    for bad in ("/abs", "C:/x", "c:x", "a/../b", "..", " .. /x"):
        with pytest.raises(ValueError, match="^Load Photo From Folder: output_folder is a folder"):
            delivery.output_subfolder(bad, "Load Photo From Folder: output_folder")


@pytest.mark.parametrize("stem, expected", [("knowles", "already finished"), ("wallin_family_1907", "held for review")])
def test_resume_retries_a_temporarily_locked_result(batch, monkeypatch, stem, expected):
    def locked(*args, **kwargs):
        raise PermissionError("in use")

    with monkeypatch.context() as patch:
        patch.setattr(Image, "open", locked)
        assert skip(batch, stem, NOT_FINISHED) is None
    assert skip(batch, stem, NOT_FINISHED) == expected
