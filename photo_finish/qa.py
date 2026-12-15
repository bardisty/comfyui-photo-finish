"""What QA Gate and Face Identity Check make of a face comparison: the per-face verdicts, the report lines and the
gate's approve/hold decision. Plain Python with no ComfyUI imports, so tests/test_qa.py can check it directly."""
import os

OK_ABOVE, CHECK_ABOVE = 0.80, 0.65   # Face Identity Check's and QA Gate's defaults; js/qa_gate.js gets them from info
MISSING = "face not found in the result"
ADDED = "face in the result that isn't in the original"


def verdict(s, ok_above, check_above):
    return (("same person", (60, 200, 90)) if s >= ok_above else
            ("check", (240, 200, 40)) if s >= check_above else ("likely changed", (235, 60, 50)))


def face_summary(faces, small, min_face, ok_above, check_above):
    """Report lines and the lowest similarity (0 when a face vanished or was added, 1 when there's nothing to judge)."""
    lines, sims = [], []
    for n, f in enumerate(faces, 1):
        s = f["similarity"]
        if s is not None:
            sims.append(s)
        v = f["note"] if s is None else verdict(s, ok_above, check_above)[0]
        lines.append(f"face {n}: {f'{s:.2f} ' if s is not None else ''}{v}")
    if small:
        lines.append(f"{small} face{'s' if small > 1 else ''} too small to judge (under {min_face}px)")
    if not faces:
        lines.insert(0, "no faces large enough to check" if small else "no faces found")
    missing = sum(f["note"] == MISSING for f in faces)
    extra = sum(f["note"] == ADDED for f in faces)
    matched = min(sims) if sims else 1.0
    lowest = 0.0 if missing or extra else matched  # a missing or invented face is a change, whatever the others score
    if missing:
        lines.insert(0, f"{missing} face{'s' if missing > 1 else ''} from the original not found in the result"
                        + (f"; the others' lowest similarity is {matched:.2f}" if sims else ""))
    elif sims:
        lines.insert(0, f"lowest similarity {matched:.2f}: " + ((f"check the added face{'s' if extra > 1 else ''}" if extra else "all same person")
                                                             if matched >= ok_above else
                                                             "check the flagged faces" if matched >= check_above else "a face likely changed"))
    if extra:
        lines.insert(1 if (missing or sims) else 0, f"{extra} face{'s' if extra > 1 else ''} in the result that the original doesn't have")
    return lines, lowest


def gate(key, approval, override="", auto_approve_faces=0.0, faces=None, small=0, lowest=1.0):
    """QA Gate's decision for one image.

    key is the image's fingerprint and approval the one saved when it was approved; override is a loaded image's
    file name. faces, small and lowest come from faceid.compare and face_summary, with faces None when original isn't
    connected. Returns {state, approved, lowest, head}: state is override, approved, auto or waiting; lowest is None when
    no face was judged; head is the report's first line, plus why an auto-approving gate held the image.
    """
    if faces is None:
        lowest, unmatched, small = None, False, 0
    else:
        judged = any(f["similarity"] is not None for f in faces)
        lowest = lowest if (judged or lowest == 0.0) else None
        # a face the original doesn't have is a change too, whatever the others score
        unmatched = any(f["similarity"] is None and f["note"] in (MISSING, ADDED) for f in faces)
    auto = bool(auto_approve_faces > 0 and lowest is not None and lowest >= auto_approve_faces
                and not unmatched and not small)   # a face too small to judge wasn't checked, so it can't pass
    state = "override" if override else "approved" if approval == key else "auto" if auto else "waiting"
    head = [{"override": f"using the loaded image {os.path.basename(override)}",
             "approved": "approved", "auto": f"auto-approved: every face scores {auto_approve_faces:.2f} or more",
             "waiting": "waiting for approval: everything after this node is on hold"}[state]]
    if auto_approve_faces > 0 and state == "waiting":
        if faces is None:
            head.append("held for you: auto_approve_faces needs original connected to score faces")
        else:
            why = (["a face is missing or added"] if unmatched else []) \
                + ([f"a face scores under {auto_approve_faces:.2f}"] if lowest is not None and lowest < auto_approve_faces else []) \
                + ([f"{small} face{'s are' if small > 1 else ' is'} too small to judge, so check by eye (or lower min_face)"] if small else [])
            head.append("held for you: " + ("; ".join(why) if why else "no face could be judged"))
    return {"state": state, "approved": state != "waiting", "lowest": lowest, "head": head}
