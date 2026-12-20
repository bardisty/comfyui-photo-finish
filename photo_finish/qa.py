"""Plain Python with no ComfyUI imports, so tests/test_qa.py can check it directly."""
import os

OK_ABOVE, CHECK_ABOVE = 0.80, 0.65   # Face Identity Check's and QA Gate's defaults; js/qa_gate.js gets them from info
MISSING = "face not found in the result"
ADDED = "face in the result that isn't in the original"


def verdict(s, ok_above, check_above):
    return (("same person", (60, 200, 90)) if s >= ok_above else
            ("check", (240, 200, 40)) if s >= check_above else ("likely changed", (235, 60, 50)))


def _near_threshold(score, digits, thresholds):
    """Would rounding make a score indistinguishable from a cutoff at this precision?"""
    rounded = round(score, digits)
    return rounded != score and any(rounded == round(t, digits) for t in thresholds)


def _threshold_text(t):
    return f"{t:.2f}" if round(t, 2) == t else str(t)


def score_text(score, ok_above, check_above, auto_approve_faces=0.0):
    """Keep ordinary labels short, but show which side of a cutoff the unrounded score falls on."""
    if score is None:
        return None
    thresholds = (ok_above, check_above)
    if auto_approve_faces > 0:
        thresholds += (auto_approve_faces,)
    if score in thresholds:
        return _threshold_text(score)
    for digits in (2, 3, 4):
        if not _near_threshold(score, digits, thresholds):
            return f"{score:.{digits}f}"
    closest = min(thresholds, key=lambda t: abs(score - t))
    return ("<" if score < closest else ">") + _threshold_text(closest)


def face_summary(faces, small, min_face, ok_above, check_above, auto_approve_faces=0.0):
    """Report lines and the lowest similarity (0 when a face vanished or was added, 1 when there's nothing to judge)."""
    thresholds = (ok_above, check_above, auto_approve_faces)
    lines, sims = [], []
    for n, f in enumerate(faces, 1):
        s = f["similarity"]
        if s is None:
            lines.append(f"face {n}: {f['note']}")
        else:
            sims.append(s)
            lines.append(f"face {n}: {score_text(s, *thresholds)} {verdict(s, ok_above, check_above)[0]}")
    if small:
        lines.append(f"{small} face{'s' if small > 1 else ''} too small to judge (under {min_face}px)")
    if not faces:
        lines.insert(0, "no faces large enough to check" if small else "no faces found")
    missing = sum(f["note"] == MISSING for f in faces)
    extra = sum(f["note"] == ADDED for f in faces)
    matched = min(sims) if sims else 1.0
    label = score_text(matched, *thresholds)
    lowest = 0.0 if missing or extra else matched  # a missing or invented face is a change, whatever the others score
    if missing:
        lines.insert(0, f"{missing} face{'s' if missing > 1 else ''} from the original not found in the result"
                        + (f"; the others' lowest similarity is {label}" if sims else ""))
    elif sims:
        if matched >= ok_above:
            summary = f"check the added face{'s' if extra > 1 else ''}" if extra else "all same person"
        else:
            summary = "check the flagged faces" if matched >= check_above else "a face likely changed"
        lines.insert(0, f"lowest similarity {label}: {summary}")
    if extra:
        lines.insert(1 if (missing or sims) else 0, f"{extra} face{'s' if extra > 1 else ''} in the result that the original doesn't have")
    return lines, lowest


def override_applies(bound, original_key):
    """Whether an image loaded with QA Gate's Load image… still applies: it was loaded for the original with fingerprint
    `bound`, so a different original (the next photo of a batch) sets it aside. An unbound one (saved before 0.4.0) or a
    gate without original keeps it."""
    return not bound or original_key is None or bound == original_key


def gate(key, approval, override="", auto_approve_faces=0.0, faces=None, small=0, lowest=1.0,
         ok_above=OK_ABOVE, check_above=CHECK_ABOVE, color_only=None, hold_reconstructed_faces=False):
    """QA Gate's decision for one image.

    key is the image's fingerprint and approval the one saved when it was approved; override is a loaded image's
    file name. faces, small and lowest come from faceid.compare and face_summary, with faces None when original isn't
    connected. With hold_reconstructed_faces on, auto-approval also requires an explicit zero from Color Only.
    The returned state is override, approved, auto or waiting; lowest is None
    when no face was judged; head is the report's first line, plus why an auto-approving gate held the image; why lists
    those reasons on their own, for QA Gate's qa output.
    """
    if faces is None:
        lowest, unmatched, small = None, False, 0
    else:
        # A missing or added face sets lowest to zero. Keep the lowest actual score for the report.
        worst = min(((f["similarity"], n) for n, f in enumerate(faces, 1) if f["similarity"] is not None), default=None)
        lowest = lowest if (worst or lowest == 0.0) else None
        # a face the original doesn't have is a change too, whatever the others score
        unmatched = any(f["similarity"] is None and f["note"] in (MISSING, ADDED) for f in faces)
    # The count also covers reconstructions below min_face, and older records without box locations.
    count = (color_only or {}).get("faces_taken_whole")
    hold = hold_reconstructed_faces and count != 0
    auto = bool(auto_approve_faces > 0 and not hold and lowest is not None and lowest >= auto_approve_faces
                and not unmatched and not small)   # a face too small to judge wasn't checked, so it can't pass
    state = "override" if override else "approved" if approval == key else "auto" if auto else "waiting"
    name = os.path.basename(override.replace("\\", "/"))   # a file name, whichever separator the path used
    limit = _threshold_text(auto_approve_faces)
    head = [{"override": f"using the loaded image {name}",
             "approved": "approved", "auto": f"auto-approved: every face scores {limit} or more",
             "waiting": "waiting for approval: everything after this node is on hold"}[state]]
    why = []
    if auto_approve_faces > 0 and state == "waiting":
        if faces is None:
            why = ["auto_approve_faces needs original connected to score faces"]
        else:
            if unmatched:
                why.append("a face is missing or added")
            if worst and worst[0] < auto_approve_faces:
                score, n = worst
                label = score_text(score, ok_above, check_above, auto_approve_faces)
                why.append(f"face {n} scored {label} (needs {limit})")
            if small:
                why.append(f"{small} face{'s are' if small > 1 else ' is'} too small to judge, so check by eye (or lower min_face)")
            if not why and lowest is None:
                why.append("no face could be judged")
        if hold:
            why.append(f"Color Only reconstructed {count} face{'s' if count != 1 else ''}"
                       if count else "to check for reconstructed faces, connect Color Only's details and enable remove_damage")
        head.append("held for you: " + "; ".join(why))
    return {"state": state, "approved": state != "waiting", "lowest": lowest, "head": head, "why": why,
            "hold_reconstructed_faces": hold_reconstructed_faces}


# the keys details() writes; Web Export keeps only these from its details input, so the manifest's qa is only ever QA Gate's
DETAIL_KEYS = ("state", "auto_approve_faces", "ok_above", "check_above", "lowest", "faces", "faces_too_small", "min_face",
               "held_because", "override")
OPTIONAL_DETAIL_KEYS = ("hold_reconstructed_faces",)


def details(d, faces, small, min_face, auto_approve_faces, ok_above, check_above, override="", size=None):
    """How the gate decided, as JSON-ready data for QA Gate's qa output and Web Export's manifest.

    d is gate()'s result, the rest what QAGate.execute passed it; faces is None when original isn't connected, and size
    the result's (width, height) for the face boxes. Keep extra precision near thresholds. An override keeps only its
    file name, so no path or image data gets into a published manifest.
    """
    def score(s):
        if s is None:
            return None
        s = float(s)
        return s if _near_threshold(s, 3, (auto_approve_faces, ok_above, check_above)) else round(s, 3)

    out = {"state": "held" if d["state"] == "waiting" else d["state"],
           "auto_approve_faces": float(auto_approve_faces), "ok_above": float(ok_above), "check_above": float(check_above),
           "lowest": score(d["lowest"]), "faces": None, "faces_too_small": None, "min_face": int(min_face),
           "held_because": list(d["why"]), "override": os.path.basename(override.replace("\\", "/")) or None}
    if faces is not None:
        w, h = size or (1, 1)
        out["faces"] = [{"score": score(f["similarity"]),
                         "verdict": f["note"] if f["similarity"] is None else verdict(f["similarity"], ok_above, check_above)[0],
                         **({"reconstructed": f["reconstructed"]} if "reconstructed" in f else {}),
                         "box": [round(float(v / s), 3) for v, s in zip(f["box"], (w, h, w, h))]} for f in faces]
        out["faces_too_small"] = int(small)
    if d["hold_reconstructed_faces"]:
        out["hold_reconstructed_faces"] = True
    return out
