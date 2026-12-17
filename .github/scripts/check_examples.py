"""Checks the example workflows: each one parses, has a template thumbnail next to it, and names the pack of every
node (comfy-core for ComfyUI's own), so ComfyUI's missing-node dialog can offer to install or update it. Every model file a
node loads carries a download link for the missing-models dialog, and the settings to check before a run are favorited
(listed in the properties panel) on blue "Change:" nodes or on the red Web Export node for its caption.
A note's text is the same in widgets_values and widgets_values_named. Every photo a Load Image or Load Photo From Folder node
opens with ships in examples/media/ and is listed in extra.photo_finish_samples, which js/samples.js copies into ComfyUI/input/
when the example opens, and every photo in examples/media/ is listed somewhere. Nothing is null where ComfyUI's workflow
schema allows a value or no key at all: the frontend reports such a workflow as invalid when the template opens."""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
PACKS = {"PhotoFinish": "photo-finish", "MiniMaxH3Pro": "minimax-h3-pro"}
MODEL_EXTS = (".safetensors", ".ckpt", ".pt", ".pth", ".gguf")
BLUE = ("#223544", "#2c4557")
ROLES = {
    ("#302219", "#3c3023"): {"MarkdownNote", "Note"},
    ("#21382b", "#2c4c3a"): {"PreviewImage", "PreviewAny", "MaskPreview", "ImageCompare"},
    ("#52282b", "#71373b"): {"SaveImage", "SaveVideo", "PhotoFinishWebExport"},
    ("#222", "#000"): {"CLIPLoader", "UNETLoader", "VAELoader", "LatentUpscaleModelLoader"},
    ("#50321f", "#764723"): {"KSampler", "SamplerCustomAdvanced"},
}
NODE_COLORS = {kind: colors for colors, kinds in ROLES.items() for kind in kinds}
FRONTEND_ONLY = {"MarkdownNote", "Note"}
SAMPLE_WIDGET = {"LoadImage": "image", "PhotoFinishLoadPhotoFromFolder": "folder"}
# optional in the frontend's workflow schema, but never null; a round trip through some tools writes them as null
NOT_NULL = ("floatingLinks", "groups", "models", "definitions")


def is_relative(p):
    return isinstance(p, str) and p != "" and not p.startswith("/") and "\\" not in p and ":" not in p and ".." not in p.split("/")


def check_samples(name, wf, nodes, problems):
    """extra.photo_finish_samples: each entry names a node whose widget still holds its sample (the file's name, or the
    subfolder of input/ it goes to), and its files exist under examples/media/. Returns the files listed."""
    samples = (wf.get("extra") or {}).get("photo_finish_samples") or []
    listed, covered = set(), set()
    for s in samples:
        node = nodes.get(str(s.get("nodeId")))
        if node is None:
            problems.append("%s: sample entry %r names no node" % (name, s))
            continue
        covered.add((str(node["id"]), s.get("widget")))
        files, sub = s.get("files") or [], s.get("subfolder")
        for f in files:
            if is_relative(f) and f.startswith("media/") and (ROOT / "examples" / f).is_file():
                listed.add(f)
            else:
                problems.append("%s: node %s's sample %r is not a file in examples/media/" % (name, node["id"], f))
        if sub is not None:
            folders = {f.rpartition("/")[0] for f in files}
            if not is_relative(sub):
                problems.append("%s: node %s's samples go to %r, not a folder inside ComfyUI/input/" % (name, node["id"], sub))
            if len(folders) != 1:
                problems.append("%s: node %s's samples come from %d folders, not one" % (name, node["id"], len(folders)))
            else:
                folder = folders.pop()
                held = sorted("%s/%s" % (folder, f.name) for f in (ROOT / "examples" / folder).iterdir() if f.is_file())
                if sorted(files) != held:
                    problems.append("%s: node %s lists %s, but examples/%s/ holds %s" % (name, node["id"], sorted(files), folder, held))
            expected = sub
        else:
            if len(files) != 1:
                problems.append("%s: node %s has %d sample files; without a subfolder it takes one" % (name, node["id"], len(files)))
            expected = files[0].rpartition("/")[2] if files else None
        value = (node.get("widgets_values_named") or {}).get(s.get("widget"))
        if value != expected:
            problems.append("%s: node %s's %s is %r, but its sample entry expects %r"
                            % (name, node["id"], s.get("widget"), value, expected))
    for node in wf.get("nodes", []):
        widget = SAMPLE_WIDGET.get(node["type"])
        if widget and (str(node["id"]), widget) not in covered:
            problems.append("%s: node %s (%s) has no sample in extra.photo_finish_samples" % (name, node["id"], node["type"]))
    return listed


problems = []
used_media = set()
examples = sorted((ROOT / "examples").glob("*.json"))
if not examples:
    problems.append("no example workflows in examples/")
for path in examples:
    try:
        wf = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        problems.append("%s: not valid JSON (%s)" % (path.name, e))
        continue
    if not wf.get("nodes"):
        problems.append("%s: no nodes" % path.name)
    nulls = [k for k in NOT_NULL if k in wf and wf[k] is None]
    nulls += ["extra.reroutes"] if "reroutes" in (wf.get("extra") or {}) and wf["extra"]["reroutes"] is None else []
    nulls += ["slot_index on %d slots" % n for n in [sum(1 for node in wf.get("nodes", [])
              for slot in (node.get("inputs") or []) + (node.get("outputs") or []) if "slot_index" in slot
              and slot["slot_index"] is None)] if n]
    if nulls:
        problems.append("%s: null %s; leave the key out instead (ComfyUI's workflow schema rejects null there)"
                        % (path.name, ", ".join(nulls)))
    if not path.with_suffix(".jpg").exists():
        problems.append("%s: no template thumbnail %s" % (path.name, path.with_suffix(".jpg").name))
    for node in wf.get("nodes", []):
        pack = next((v for k, v in PACKS.items() if node["type"].startswith(k)), None)
        if pack is None and node["type"] not in FRONTEND_ONLY:
            pack = "comfy-core"
        got = node.get("properties", {}).get("cnr_id")
        if got != pack:
            problems.append("%s: node %s (%s) has cnr_id %r, expected %r" % (path.name, node["id"], node["type"], got, pack))
        colors = (node.get("color"), node.get("bgcolor"))
        editable = (node.get("title") or "").startswith("Change:")
        expected = NODE_COLORS.get(node["type"], BLUE if editable else (None, None))
        if colors != expected or editable != (colors == BLUE):
            problems.append("%s: node %s (%s) has colors %r, expected %r. Only blue settings use Change: titles."
                            % (path.name, node["id"], node["type"], colors, expected))
        named = (node.get("widgets_values_named") or {}).get("text")
        if node["type"] in FRONTEND_ONLY and named is not None and named != (node.get("widgets_values") or [None])[0]:
            problems.append("%s: note %s (%r) has different text in widgets_values_named" % (path.name, node["id"], node.get("title")))
        links = {m.get("name"): m for m in node.get("properties", {}).get("models") or []}
        for value in node.get("widgets_values") or []:
            if not (isinstance(value, str) and value.endswith(MODEL_EXTS)):
                continue
            link = links.get(value)
            if not link:
                problems.append("%s: node %s (%s) loads %s without a download link in properties.models"
                                % (path.name, node["id"], node["type"], value))
            elif not (link.get("directory") and link.get("url", "").startswith("https://huggingface.co/")
                      and "/resolve/" in link["url"] and link["url"].endswith("/" + value)):
                problems.append("%s: node %s has a malformed download link for %s" % (path.name, node["id"], value))
    nodes = {str(n["id"]): n for n in wf.get("nodes", [])}
    favorites = ((wf.get("extra") or {}).get("favoritedWidgets") or {}).get("favorites") or []
    if not favorites:
        problems.append("%s: no favorited inputs (extra.favoritedWidgets)" % path.name)
    for fav in favorites:
        node = nodes.get(fav.get("nodeLocatorId"))
        if node is None:
            problems.append("%s: favorite %r names no node" % (path.name, fav))
            continue
        widgets = {i["widget"]["name"] for i in node.get("inputs", []) if i.get("widget")}
        if fav.get("widgetName") not in widgets:
            problems.append("%s: favorite %r: node %s has no widget %r"
                            % (path.name, fav, node["id"], fav.get("widgetName")))
        export_caption = node["type"] == "PhotoFinishWebExport" and fav.get("widgetName") == "caption"
        if not export_caption and (node.get("color"), node.get("bgcolor")) != BLUE:
            problems.append("%s: favorited input %r needs a blue settings node" % (path.name, fav))
    used_media |= check_samples(path.name, wf, nodes, problems)

for f in sorted((ROOT / "examples" / "media").rglob("*")):
    rel = f.relative_to(ROOT / "examples").as_posix()
    if f.is_file() and rel not in used_media:
        problems.append("examples/%s ships with the pack, but no example lists it in extra.photo_finish_samples" % rel)

print("\n".join(problems) or "%d example workflows OK" % len(examples))
sys.exit(1 if problems else 0)
