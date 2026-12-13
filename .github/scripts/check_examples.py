"""Checks the example workflows: each one parses, has a template thumbnail next to it, and names the pack of every
node (comfy-core for ComfyUI's own), so ComfyUI's missing-node dialog can offer to install or update it. Every model file a
node loads carries a download link for the missing-models dialog, and the settings to check before a run are favorited
(listed in the properties panel) on nodes colored green, whose titles start with "Change:" so the cue works without
color. A note's text is the same in widgets_values and widgets_values_named."""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
PACKS = {"PhotoFinish": "photo-finish", "MiniMaxH3Pro": "minimax-h3-pro"}
MODEL_EXTS = (".safetensors", ".ckpt", ".pt", ".pth", ".gguf")
GREEN = ("#232", "#353")
FRONTEND_ONLY = {"MarkdownNote", "Note"}

problems = []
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
    if not path.with_suffix(".jpg").exists():
        problems.append("%s: no template thumbnail %s" % (path.name, path.with_suffix(".jpg").name))
    for node in wf.get("nodes", []):
        pack = next((v for k, v in PACKS.items() if node["type"].startswith(k)), None)
        if pack is None and node["type"] not in FRONTEND_ONLY:
            pack = "comfy-core"
        got = node.get("properties", {}).get("cnr_id")
        if got != pack:
            problems.append("%s: node %s (%s) has cnr_id %r, expected %r" % (path.name, node["id"], node["type"], got, pack))
        green = (node.get("color"), node.get("bgcolor")) == GREEN
        if green != (node.get("title") or "").startswith("Change:"):
            problems.append("%s: node %s (%s) is %s but its title %r %s with \"Change:\""
                            % (path.name, node["id"], node["type"], "green" if green else "not green", node.get("title"),
                               "doesn't start" if green else "starts"))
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
        if (node.get("color"), node.get("bgcolor")) != GREEN:
            problems.append("%s: favorited node %s (%s) isn't colored green %s/%s" % ((path.name, node["id"], node["type"]) + GREEN))

print("\n".join(problems) or "%d example workflows OK" % len(examples))
sys.exit(1 if problems else 0)
