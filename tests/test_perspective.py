import json
import math

import pytest
import torch
from hypothesis import assume, given, strategies as st

from photo_finish import perspective as P

FIXED = {k: v for k, v in P.ASPECTS.items() if isinstance(v, float)}
SIZES = st.tuples(st.integers(8, 6000), st.integers(8, 6000))
UNIT = st.floats(0, 1, allow_nan=False)


def turns(quad):
    """The sine of the turn at each corner of an ordered pixel quad (positive = clockwise on screen)."""
    out = []
    for i in range(4):
        a, b, c = quad[i - 1], quad[i], quad[(i + 1) % 4]
        e1, e2 = (b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1])
        n = math.hypot(*e1) * math.hypot(*e2)
        out.append((e1[0] * e2[1] - e1[1] * e2[0]) / n if n else 0.0)
    return out


@st.composite
def print_corners(draw, min_turn=0.1):
    """Normalized corners of a print shot at an angle: one corner near each frame corner, in any order."""
    cells = [(0, 0), (1, 0), (1, 1), (0, 1)]
    pts = [[cx * 0.55 + draw(st.floats(0, 0.45)), cy * 0.55 + draw(st.floats(0, 0.45))] for cx, cy in cells]
    W, H = draw(SIZES)
    ordered = P.order_corners(pts)
    assume(min(turns([[x * W, y * H] for x, y in ordered])) > min_turn)   # well clear of the cut-off
    return draw(st.permutations(pts)), W, H


@given(print_corners())
def test_order_starts_top_left_and_runs_clockwise(case):
    pts, W, H = case
    ordered = P.order_corners(pts)
    assert sorted(map(tuple, ordered)) == sorted(map(tuple, pts))
    assert ordered[0] == min(pts, key=lambda p: p[0] + p[1])
    assert all(t > 0 for t in turns([[x * W, y * H] for x, y in ordered]))


@given(print_corners(), st.randoms())
def test_order_ignores_input_order(case, rnd):
    pts = case[0]
    shuffled = pts[:]
    rnd.shuffle(shuffled)
    assert P.order_corners(shuffled) == P.order_corners(pts)


@given(st.one_of(st.text(), st.from_regex(r"\[\[.*\]\]", fullmatch=True)))
def test_parse_corners_never_raises(text):
    pts = P.parse_corners(text)
    assert len(pts) == 4 and all(len(p) == 2 and all(math.isfinite(v) for v in p) for p in pts)


@given(st.lists(st.tuples(UNIT, UNIT), min_size=4, max_size=4))
def test_parse_corners_reads_what_the_editor_writes(pts):
    assert P.parse_corners(json.dumps(pts)) == P.order_corners([list(p) for p in pts])


@pytest.mark.parametrize("text", ["", "  ", "null", "[]", "[[0,0],[1,0],[1,1]]", '[["0",0],[1,0],[1,1],[0,1]]',
                                  "[[true,0],[1,0],[1,1],[0,1]]", "[[NaN,0],[1,0],[1,1],[0,1]]",
                                  "[[1e400,0],[1,0],[1,1],[0,1]]", "[[0,0,0],[1,0],[1,1],[0,1]]", '{"a": 1}'])
def test_parse_corners_falls_back_to_the_full_frame(text):
    assert P.parse_corners(text) == P.FULL


@given(print_corners(), st.sampled_from(list(P.ASPECTS)), st.sampled_from([0.0, 0.01, 0.05, 0.2]))
def test_geometry_gives_a_sane_size(case, aspect, margin):
    pts, W, H = case
    quad, w, h, ratio, _ = P.geometry(P.order_corners(pts), W, H, aspect, margin)
    assert isinstance(w, int) and isinstance(h, int) and w >= 8 and h >= 8
    assert math.isfinite(ratio) and ratio > 0
    if aspect in FIXED and min(w, h) > 50:   # rounding to whole pixels dominates below that
        assert max(w / h, h / w) == pytest.approx(FIXED[aspect], rel=0.03)


@given(print_corners(), st.sampled_from(list(P.ASPECTS)))
def test_margin_only_adds(case, aspect):
    pts, W, H = case
    c = P.order_corners(pts)
    _, w0, h0, *_ = P.geometry(c, W, H, aspect, 0.0)
    _, w1, h1, *_ = P.geometry(c, W, H, aspect, 0.1)
    assert w1 >= w0 and h1 >= h0


@given(print_corners())
def test_homography_maps_the_unit_square_onto_the_quad(case):
    pts, W, H = case
    quad = [[x * W, y * H] for x, y in P.order_corners(pts)]
    Hm = P.homography(P.FULL, quad)
    for (u, v), (x, y) in zip(P.FULL, quad):
        p = Hm @ torch.tensor([u, v, 1.0], dtype=torch.float64)
        assert float(p[0] / p[2]) == pytest.approx(x, abs=1e-6)
        assert float(p[1] / p[2]) == pytest.approx(y, abs=1e-6)


@given(st.integers(8, 24), st.integers(8, 24), st.integers(0, 2**32 - 1))
def test_full_frame_warp_is_the_identity(h, w, seed):
    img = torch.rand(h, w, 3, generator=torch.Generator().manual_seed(seed))
    out, _ = P.warp(img, P.FULL, "auto (average edge lengths)")
    assert out.shape == img.shape
    assert torch.allclose(out, img, atol=1e-5)


# corners the editor lets you drag into but no print looks like

@given(SIZES, UNIT, UNIT, st.permutations(range(4)))
def test_two_handles_on_one_spot_are_refused(size, x, y, perm):
    pts = [[x, y], [x, y], [1 - x, 0.5], [0.5, 1 - y]]
    with pytest.raises(ValueError, match="handles"):
        P.geometry(P.order_corners([pts[i] for i in perm]), *size)


@given(SIZES, print_corners(), st.floats(0.05, 0.95), st.permutations(range(4)))
def test_three_handles_in_a_line_are_refused(size, case, t, perm):
    a, b, _, d = case[0]
    pts = [a, b, [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t], d]
    with pytest.raises(ValueError, match="handles"):
        P.geometry(P.order_corners([pts[i] for i in perm]), *size)


@given(SIZES, print_corners(), st.floats(0.05, 0.9), st.floats(0.05, 0.9))
def test_a_handle_inside_the_others_is_refused(size, case, s, t):
    a, b, c, _ = case[0]
    wa, wb, wc = s, t, 1.0   # positive weights put the point strictly inside the triangle abc
    inside = [(wa * a[i] + wb * b[i] + wc * c[i]) / (wa + wb + wc) for i in range(2)]
    with pytest.raises(ValueError, match="handles"):
        P.geometry(P.order_corners([a, b, c, inside]), *size)


def test_refused_corners_reach_warp_as_a_clear_error():
    with pytest.raises(ValueError, match="handles"):
        P.warp(torch.rand(30, 40, 3), P.parse_corners("[[0,0],[0,0],[1,1],[0,1]]"))
