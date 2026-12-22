"""js/corner_pin.js re-implements perspective.py so that its live preview has the size the server will produce;
the crop downstream depends on the two agreeing.

Needs bun or node on PATH; skipped otherwise, except on CI, where a missing runtime fails.
"""
import json
import math
import os
import shutil
import subprocess

import pytest
from hypothesis import given, strategies as st

from conftest import ROOT
from photo_finish import perspective as P

RUNTIME = shutil.which("bun") or shutil.which("node")
pytestmark = pytest.mark.skipif(RUNTIME is None and not os.environ.get("CI"),
                                reason="needs bun or node to run js/corner_pin.js")

HARNESS = """
import { createInterface } from "node:readline";
for await (const line of createInterface({ input: process.stdin })) {
  const k = JSON.parse(line);
  const out = k.op === "parse" ? orderCorners(parse(k.text)) : outputGeometry(k.corners, k.W, k.H, k.aspect, k.labels, k.margin);
  process.stdout.write(JSON.stringify(out && (k.op === "parse" ? out : { quad: out.quad, w: out.w, h: out.h })) + "\\n");
}
"""


@pytest.fixture(scope="module")
def js(tmp_path_factory):
    assert RUNTIME, "neither bun nor node is on PATH, so the editor can't be checked against the server"
    source = (ROOT / "js" / "corner_pin.js").read_text(encoding="utf-8")
    end = source.index("async function renderPreview(")   # everything above it is pure; below it needs a browser
    pure = "\n".join(line for line in source[:end].splitlines() if not line.startswith("import "))
    script = tmp_path_factory.mktemp("js") / "corner_pin_pure.mjs"
    script.write_text(pure + HARNESS, encoding="utf-8")
    proc = subprocess.Popen([RUNTIME, str(script)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                            encoding="utf-8", bufsize=1)

    def ask(**request):
        proc.stdin.write(json.dumps(request) + "\n")
        proc.stdin.flush()
        line = proc.stdout.readline()
        assert line, f"{RUNTIME} exited: return code {proc.poll()}"
        return json.loads(line)

    yield ask
    proc.stdin.close()
    proc.wait(timeout=10)


# what the editor stores: four points, rounded to 5 decimals (serialize() in corner_pin.js); the editor keeps them in
# 0..1, but corners edited by hand or sent through the API can lie a little outside the frame
COORD = st.floats(-0.2, 1.2).map(lambda v: round(v, 5))
CORNERS = st.lists(st.lists(COORD, min_size=2, max_size=2), min_size=4, max_size=4)


@st.composite
def snapped_corners(draw):
    """Corners on a coarse grid, so that ties (equal angles, equal x + y, three in a line) come up often."""
    v = st.integers(0, 10).map(lambda i: i / 10)
    return [[draw(v), draw(v)] for _ in range(4)]


@given(st.one_of(CORNERS, snapped_corners()), st.integers(8, 6000), st.integers(8, 6000),
       st.sampled_from(list(P.ASPECTS)), st.sampled_from([0.0, 0.005, 0.015, 0.05, 0.2]))
def test_preview_size_matches_the_server(js, corners, W, H, aspect, margin):
    text = json.dumps(corners)
    got = js(op="geometry", corners=json.loads(text), W=W, H=H, aspect=aspect, labels=list(P.ASPECTS), margin=margin)
    try:
        quad, w, h, *_ = P.geometry(P.parse_corners(text), W, H, aspect, margin)
    except ValueError:
        assert got is None, "the server refuses these corners, but the editor previews them"
        return
    assert got is not None, "the editor refuses corners that the server accepts"
    assert (got["w"], got["h"]) == (w, h)
    assert got["quad"] == quad


@pytest.mark.parametrize("W,H", [(2323, 4265), (2322, 4267)])
def test_equal_average_edges_choose_landscape_in_both_runtimes(js, W, H):
    # A symmetric kite. The two sizes used to round toward portrait in Bun and Python respectively.
    corners = [[0.9, 0.0], [0.9, 0.9], [1.0, 0.7], [0.8, 0.7]]
    aspect = "5:4 (4x5, 8x10)"
    got = js(op="geometry", corners=corners, W=W, H=H, aspect=aspect, labels=list(P.ASPECTS), margin=0)
    _, w, h, *_ = P.geometry(P.order_corners(corners), W, H, aspect)
    assert w > h
    assert (got["w"], got["h"]) == (w, h)


JSONISH = st.recursive(st.none() | st.booleans() | st.integers() | st.floats() | st.text(max_size=3),
                       lambda inner: st.lists(inner, max_size=5), max_leaves=12)


@given(st.one_of(st.text(), JSONISH.map(json.dumps), CORNERS.map(json.dumps),
                 st.lists(st.lists(JSONISH, min_size=2, max_size=2), min_size=4, max_size=4).map(json.dumps)))
def test_the_editor_reads_corners_like_the_server(js, text):
    got = js(op="parse", text=text)
    want = P.parse_corners(text)
    assert all(math.isfinite(v) for p in want for v in p)
    assert got == want
