from hypothesis import given, strategies as st

from photo_finish import qa


def face(s=None, note=""):
    return {"box": (0, 0, 10, 10), "similarity": s, "note": note}


def run(faces, small=0, auto=0.8, approval="", override="", min_face=96):
    """QA Gate's path: the face summary feeds the gate, as in QAGate.execute."""
    lowest = qa.face_summary(faces, small, min_face, qa.OK_ABOVE, qa.CHECK_ABOVE)[1] if faces is not None else 1.0
    return qa.gate("key", approval, override, auto, faces, small, lowest)


# --- face_summary ---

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
    # custom thresholds move the same scores
    lines, _ = qa.face_summary([face(0.7)], 0, 96, 0.6, 0.4)
    assert lines[-1] == "face 1: 0.70 same person"


# --- gate ---

def test_every_face_at_or_above_the_threshold_auto_approves():
    d = run([face(0.85), face(0.80)])
    assert d["state"] == "auto" and d["approved"] and d["lowest"] == 0.80
    assert d["head"] == ["auto-approved: every face scores 0.80 or more"]


def test_one_low_face_holds_and_says_why():
    d = run([face(0.95), face(0.79)])
    assert d["state"] == "waiting" and not d["approved"]
    assert d["head"][1] == "held for you: a face scores under 0.80"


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
