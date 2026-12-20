from hypothesis import given, strategies as st

from photo_finish import qa


def face(s=None, note=""):
    return {"box": (0, 0, 10, 10), "similarity": s, "note": note}


def run(faces, small=0, auto=0.8, approval="", override="", min_face=96, **kwargs):
    """QA Gate's path: the face summary feeds the gate, as in QAGate.execute."""
    lowest = qa.face_summary(faces, small, min_face, qa.OK_ABOVE, qa.CHECK_ABOVE, auto)[1] if faces is not None else 1.0
    return qa.gate("key", approval, override, auto, faces, small, lowest, **kwargs)


def test_reconstructions_follow_location_after_resize_and_reordering():
    from photo_finish import faceid, delivery
    import json

    faces = [face(0.91), face(0.99)]
    faces[0]["box"] = (120, 30, 180, 90)
    faces[1]["box"] = (20, 10, 80, 90)
    small = [0.45, 0.25, 0.5, 0.35]
    boxes = [small, [0.11, 0.09, 0.39, 0.91]]
    assert faceid.mark_reconstructions(faces, boxes, (200, 100)) == [small]
    decision = run(faces, color_only={"faces_taken_whole": 2}, hold_reconstructed_faces=True)
    record = qa.details(decision, faces, 0, 96, 0.8, 0.8, 0.65, size=(200, 100))
    exported, note = delivery.parse_details(json.dumps(record))
    assert not note and exported["hold_reconstructed_faces"]
    assert [f["reconstructed"] for f in exported["faces"]] == [False, True]
    assert [f["score"] for f in exported["faces"]] == [0.91, 0.99]
    assert exported["held_because"] == ["Color Only reconstructed 2 faces"]


def test_reconstruction_marks_the_best_overlap_only():
    from photo_finish import faceid
    faces = [face(0.87), face(0.96)]
    faces[0]["box"] = (3, 0, 13, 10)
    assert not faceid.mark_reconstructions(faces, [[0, 0, 0.5, 1]], (20, 10))
    assert [f["reconstructed"] for f in faces] == [False, True]


def test_reconstruction_hold_is_optional_and_respects_manual_choices():
    record = {"faces_taken_whole": 1}   # older count-only record, or a face too small to match
    assert run([face(0.99)], color_only=record)["state"] == "auto"
    options = dict(color_only=record, hold_reconstructed_faces=True)
    held = run([face(0.99)], **options)
    assert not held["approved"] and held["lowest"] == 0.99
    assert held["why"] == ["Color Only reconstructed 1 face"]
    assert run([face(0.99)], approval="key", **options)["state"] == "approved"
    assert run([face(0.99)], override="other.png", **options)["state"] == "override"
    assert run([face(0.99)], auto=0, **options)["why"] == []
    assert len(run([face(0.49), face(note=qa.MISSING)], small=1, **options)["why"]) == 4


def test_reconstruction_hold_needs_an_explicit_zero_to_auto_approve():
    for record in (None, {"faces_taken_whole": None}):
        d = run([face(0.98)], color_only=record, hold_reconstructed_faces=True)
        assert not d["approved"] and "remove_damage" in d["why"][0]
    d = run([face(0.98)], color_only={"faces_taken_whole": 0}, hold_reconstructed_faces=True)
    assert d["state"] == "auto"


def test_no_faces_has_nothing_to_judge():
    lines, lowest = qa.face_summary([], 0, 96, qa.OK_ABOVE, qa.CHECK_ABOVE)
    assert lowest == 1.0 and lines == ["no faces found"]


def test_a_missing_or_added_face_scores_zero_whatever_the_others_score():
    for note in (qa.MISSING, qa.ADDED):
        _, lowest = qa.face_summary([face(0.99), face(note=note)], 0, 96, qa.OK_ABOVE, qa.CHECK_ABOVE)
        assert lowest == 0.0


def test_verdicts_follow_the_thresholds():
    lines, lowest = qa.face_summary([face(0.9), face(0.7), face(0.5)], 0, 96, 0.8, 0.65)
    assert lowest == 0.5
    assert lines[1:] == ["face 1: 0.90 same person", "face 2: 0.70 check", "face 3: 0.50 likely changed"]
    lines, _ = qa.face_summary([face(0.7)], 0, 96, 0.6, 0.4)
    assert lines[-1] == "face 1: 0.70 same person"


def test_every_face_at_or_above_the_threshold_auto_approves():
    d = run([face(0.85), face(0.80)])
    assert d["state"] == "auto" and d["approved"] and d["lowest"] == 0.80
    assert d["head"] == ["auto-approved: every face scores 0.80 or more"]


def test_one_low_face_holds_and_says_why():
    d = run([face(0.95), face(0.79)])
    assert d["state"] == "waiting" and not d["approved"]
    assert d["head"][1] == "held for you: face 2 scored 0.79 (needs 0.80)"


def test_scores_either_side_of_the_cutoff_read_differently():
    faces = [face(0.801), face(0.799)]
    lines, lowest = qa.face_summary(faces, 0, 96, 0.8, 0.65)
    assert lines == ["lowest similarity 0.799: check the flagged faces",
                     "face 1: 0.801 same person", "face 2: 0.799 check"]
    assert lowest == 0.799
    assert run(faces)["why"] == ["face 2 scored 0.799 (needs 0.80)"]
    assert run(faces[:1])["state"] == "auto"
    assert qa.score_text(0.6499, 0.8, 0.65) == "0.6499"
    assert qa.score_text(0.001, 0.8, 0.65, 0.0) == "0.00"  # automatic approval is off


def test_approval_has_its_own_threshold_even_for_a_green_face():
    faces = [face(0.8249)]
    lines, _ = qa.face_summary(faces, 0, 96, 0.8, 0.65, 0.825)
    assert lines[-1] == "face 1: 0.8249 same person"
    assert run(faces, auto=0.825)["why"] == ["face 1 scored 0.8249 (needs 0.825)"]
    assert run([face(0.825)], auto=0.825)["head"] == ["auto-approved: every face scores 0.825 or more"]


def test_even_tiny_differences_survive_display_and_export():
    for s, label, state in [(0.7999999, "<0.80", "held"), (0.80, "0.80", "auto"), (0.8000001, ">0.80", "auto")]:
        assert qa.score_text(s, 0.8, 0.65) == label
        out = details([face(s)])
        assert out["state"] == state
        assert out["faces"][0]["score"] == out["lowest"] == s


def test_a_missing_face_holds_even_when_the_rest_pass():
    d = run([face(0.99), face(note=qa.MISSING)])
    assert not d["approved"] and d["lowest"] == 0.0
    assert "a face is missing or added" in d["head"][1]


def test_an_added_face_holds_even_with_no_other_face_judged():
    d = run([face(note=qa.ADDED)])
    assert not d["approved"] and d["lowest"] == 0.0


def test_a_face_too_small_to_judge_holds():
    d = run([face(0.95)], small=1)
    assert not d["approved"]
    assert d["head"][1] == "held for you: 1 face is too small to judge, so check by eye (or lower min_face)"
    assert "2 faces are too small" in run([face(0.95)], small=2)["head"][1]


def test_a_photo_with_no_faces_is_held_for_a_person():
    d = run([])
    assert not d["approved"] and d["lowest"] is None
    assert d["head"][1] == "held for you: no face could be judged"


def test_auto_approval_needs_original_connected():
    d = run(None)
    assert not d["approved"] and d["lowest"] is None
    assert d["head"][1] == "held for you: auto_approve_faces needs original connected to score faces"


def test_off_always_asks_and_gives_no_held_line():
    d = run([face(0.99)], auto=0.0)
    assert d["state"] == "waiting" and d["head"] == ["waiting for approval: everything after this node is on hold"]


def test_a_saved_approval_passes_whatever_the_faces_score():
    d = run([face(0.1), face(note=qa.MISSING)], approval="key")
    assert d["state"] == "approved" and d["approved"] and d["head"] == ["approved"]


def test_an_approval_for_another_image_does_not_pass():
    assert not run([face(0.1)], approval="other")["approved"]


def test_a_loaded_image_passes_and_names_its_file():
    d = run([face(0.1)], override="sub/take_3.png")
    assert d["state"] == "override" and d["approved"]
    assert d["head"] == ["using the loaded image take_3.png"]


SCORE = st.floats(0.0, 1.0, allow_nan=False)
FACE = st.one_of(SCORE.map(face), st.sampled_from([qa.MISSING, qa.ADDED]).map(lambda n: face(note=n)))


@given(st.lists(FACE, max_size=6), st.integers(0, 2), st.floats(0.01, 1.0, allow_nan=False))
def test_auto_approval_is_exactly_every_face_judged_and_passing(faces, small, threshold):
    scores = [f["similarity"] for f in faces]
    expect = (bool(scores) and all(s is not None and s >= threshold for s in scores) and small == 0)
    d = run(faces, small=small, auto=threshold)
    assert (d["state"] == "auto") == expect
    assert d["approved"] == expect
    if not expect:
        assert d["head"][1].startswith("held for you: ")


def details(faces, small=0, auto=0.8, approval="", override="", size=(1000, 500)):
    d = run(faces, small=small, auto=auto, approval=approval, override=override)
    return qa.details(d, faces, small, 96, auto, qa.OK_ABOVE, qa.CHECK_ABOVE, override, size)


def test_details_of_an_auto_approval_round_the_scores_and_place_the_faces():
    f = face(0.876543)
    f["box"] = (100, 50, 300, 250)
    out = details([f, face(0.91)])
    assert out == {"state": "auto", "auto_approve_faces": 0.8, "ok_above": 0.8, "check_above": 0.65, "lowest": 0.877,
                   "faces": [{"score": 0.877, "verdict": "same person", "box": [0.1, 0.1, 0.3, 0.5]},
                             {"score": 0.91, "verdict": "same person", "box": [0.0, 0.0, 0.01, 0.02]}],
                   "faces_too_small": 0, "min_face": 96, "held_because": [], "override": None}


def test_details_of_a_held_photo_say_why_with_missing_and_added_faces():
    out = details([face(0.7), face(note=qa.MISSING), face(note=qa.ADDED)], small=1)
    assert out["state"] == "held" and out["lowest"] == 0.0
    assert [(f["score"], f["verdict"]) for f in out["faces"]] == [(0.7, "check"), (None, qa.MISSING), (None, qa.ADDED)]
    assert out["faces_too_small"] == 1
    assert out["held_because"] == ["a face is missing or added", "face 1 scored 0.70 (needs 0.80)",
                                   "1 face is too small to judge, so check by eye (or lower min_face)"]


def test_details_of_a_hand_approval_keep_the_scores_that_failed_auto_approval():
    out = details([face(0.4)], approval="key")
    assert out["state"] == "approved" and out["held_because"] == [] and out["faces"][0]["verdict"] == "likely changed"


def test_details_of_a_loaded_image_keep_only_its_file_name():
    for override in ("sub/take_3.png", "sub\\take_3.png"):
        out = details([face(0.9)], override=override)
        assert out["state"] == "override" and out["override"] == "take_3.png"


def test_details_without_original_have_no_faces():
    out = details(None)
    assert out["faces"] is None and out["faces_too_small"] is None and out["lowest"] is None
    assert out["held_because"] == ["auto_approve_faces needs original connected to score faces"]
    assert details(None, auto=0.0)["held_because"] == []   # a gate that always asks gives no reason


@given(st.lists(FACE, max_size=6), st.integers(0, 2), st.floats(0.0, 1.0, allow_nan=False))
def test_details_are_plain_json_and_round_without_crossing_a_threshold(faces, small, threshold):
    import json
    out = details(faces, small=small, auto=threshold)
    assert json.loads(json.dumps(out)) == out
    assert out["auto_approve_faces"] == threshold
    for f, source in zip(out["faces"], faces):
        s = source["similarity"]
        if s is None:
            assert f["score"] is None
            continue
        assert f["score"] in (s, round(s, 3))
        for limit in (qa.OK_ABOVE, qa.CHECK_ABOVE, threshold):
            assert (f["score"] >= limit) == (s >= limit)
    assert out["state"] in ("auto", "held") and (out["state"] == "held") == bool(out["held_because"] or threshold == 0)


def test_details_write_exactly_the_keys_web_export_keeps():
    assert tuple(details([face(0.9)])) == qa.DETAIL_KEYS
    assert tuple(details(None)) == qa.DETAIL_KEYS


def test_a_loaded_image_counts_only_for_the_photo_it_was_loaded_for():
    assert qa.override_applies("abc", "abc")
    assert not qa.override_applies("abc", "def")        # the batch's next photo: set aside
    assert qa.override_applies("", "def")               # loaded before 0.4.0, not bound: kept as before
    assert qa.override_applies("abc", None)             # no original connected: nothing to tell photos apart


def test_a_missing_face_beside_passing_faces_is_held_for_that_alone():
    d = run([face(0.99), face(0.95), face(note=qa.MISSING)])
    assert not d["approved"] and d["lowest"] == 0.0
    assert d["why"] == ["a face is missing or added"]
