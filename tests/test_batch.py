"""The batch filter behind Load Photo From Folder's `only`: Output Names' file names, SaveImage's counters, and which
photos each mode skips. Checked on a temp output folder, the way a batch leaves it."""
import os
import time

import pytest
from hypothesis import given, strategies as st

from photo_finish import delivery

EVERY, NOT_FINISHED, HELD = delivery.BATCH_ONLY


def touch(folder, *names):
    os.makedirs(folder, exist_ok=True)
    for n in names:
        with open(os.path.join(folder, n), "wb") as f:
            f.write(b"x")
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
    assert status(batch, "two_women") == {"after": [], "review": []}   # no folder yet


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


def test_each_mode_skips_the_right_photos(batch):
    done, held, new = status(batch, "knowles"), status(batch, "wallin_family_1907"), status(batch, "two_women")
    assert [delivery.batch_skip(EVERY, s) for s in (done, held, new)] == [None, None, None]
    assert [delivery.batch_skip(NOT_FINISHED, s) for s in (done, held, new)] == ["already finished", "held for review", None]
    assert [delivery.batch_skip(HELD, s) for s in (done, held, new)] == ["already finished", None, "not held for review"]


def test_a_held_photo_approved_later_counts_as_finished(batch):
    touch(batch / "wallin-family-1907", "wallin-family-1907_2_after_00001_.png")
    s = status(batch, "wallin_family_1907")
    assert delivery.batch_skip(HELD, s) == delivery.batch_skip(NOT_FINISHED, s) == "already finished"


def test_names_that_differ_only_in_case_share_one_folder(batch):
    # Family.jpg and family.png both become "family": the second sees the first's results, which the node reports
    touch(batch / "family", "family_2_after_00001_.png")
    assert delivery.photo_slug("Family") == delivery.photo_slug("family") == "family"
    assert delivery.batch_skip(NOT_FINISHED, status(batch, "Family")) == "already finished"


def test_accented_and_spaced_names_match_output_names(batch):
    touch(batch / "jose-et-chloe-1952", "jose-et-chloe-1952_2_review_00001_.png")
    for stem in ("José et Chloé 1952", "jose_et_chloe_1952", "  JOSÉ-ET-CHLOÉ  (1952) "):
        assert delivery.batch_skip(HELD, status(batch, stem)) is None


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
