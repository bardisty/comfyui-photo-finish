"""Find a saved restoration that this run would only make again.

A saved picture counts only if everything behind it is the same: the photo's pixels, the known facts and every setting
upstream, seeds included. The restore model would then return that very picture, so using it saves the time and changes
nothing else. Each saved PNG carries the two fingerprints it was made with.
"""
import hashlib
import json
import os
import re

from PIL import Image

RECORD = "photo_finish_restoration"
BATCH_LOADER = "PhotoFinishLoadPhotoFromFolder"
CONNECT = {0: "its photo, or the crop made from it, to original", 2: "its notes to known_facts"}


def _is_link(value):
    return isinstance(value, list) and len(value) == 2 and isinstance(value[0], str) and isinstance(value[1], int)


def recipe(prompt, node_id, known_facts=""):
    """A fingerprint of the settings behind `restored`, whatever the nodes are numbered.

    `original` and `known_facts` count by their content, not by where they come from: a batch loads each photo through
    the same nodes. Anything else a batch loader feeds in can't be read from the prompt, so refuse to guess."""
    inputs = (prompt or {}).get(node_id, {}).get("inputs", {})
    given = {tuple(inputs[name]): name for name in ("original", "known_facts") if _is_link(inputs.get(name))}
    nodes = {}

    def value(v):
        if not _is_link(v):
            return v
        if tuple(v) in given:
            return {"given": given[tuple(v)]}
        return {"node": node(v[0], v[1]), "output": v[1]}

    def node(key, output):
        entry = prompt.get(key)
        if not entry:
            raise ValueError("connect nodes whose settings are part of the workflow")
        if entry["class_type"] == BATCH_LOADER:
            raise ValueError("connect Load Photo From Folder's outputs here as well: "
                             + CONNECT.get(output, "only its photo and notes can be compared"))
        if key not in nodes:
            made = [entry["class_type"], {name: value(v) for name, v in sorted(entry["inputs"].items())}]
            nodes[key] = hashlib.sha256(json.dumps(made, sort_keys=True).encode("ascii")).hexdigest()
        return nodes[key]

    if not _is_link(inputs.get("restored")):
        raise ValueError("connect restored")
    made = [value(inputs["restored"]), known_facts]
    return hashlib.sha256(json.dumps(made, sort_keys=True).encode("ascii")).hexdigest()


def record(original_key, recipe_key):
    return {"original": original_key, "recipe": recipe_key}


def saves(folder, stem):
    """The PNGs under this name, newest first by Save Image's counter: <stem>_00001_.png."""
    pattern = re.compile(re.escape(stem) + r"_(\d+)_\.png", re.IGNORECASE)
    try:
        names = os.listdir(folder)
    except FileNotFoundError:
        return []
    found = [(int(m[1]), name) for name in names if (m := pattern.fullmatch(name))]
    return [name for _, name in sorted(found, reverse=True)]


def made_with(path):
    """The fingerprints in a saved PNG, or None. Reads the header, not the pixels."""
    try:
        with Image.open(path, formats=["PNG"]) as im:
            value = json.loads(im.info.get(RECORD, "null"))
    except (OSError, ValueError, SyntaxError, RecursionError, Image.DecompressionBombError):
        return None
    return value if isinstance(value, dict) else None
