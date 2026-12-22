import json
import math

import pytest
import torch
from hypothesis import assume, example, given, settings, strategies as st

from images import SEED, texture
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


@st.composite
def small_print(draw):
    pts = draw(print_corners())[0]
    W, H = draw(st.integers(24, 96)), draw(st.integers(24, 96))
    assume(min(turns([[x * W, y * H] for x, y in P.order_corners(pts)])) > 0.1)
    return P.order_corners(pts), W, H


@given(small_print(), st.sampled_from(list(P.ASPECTS)), st.sampled_from([0.0, 0.05, 0.2]), SEED)
def test_a_mask_lands_on_the_same_pixels_as_the_image(case, aspect, margin, seed):
    corners, W, H = case
    img = texture(H, W, seed, grain=0.0)
    plain, _ = P.warp(img, corners, aspect, margin)
    out, info = P.warp(img, corners, aspect, margin, [img[..., 1], img[..., 0]])
    assert torch.equal(out, plain)
    for m, ch in zip(info["masks"], (1, 0)):
        assert m.shape == out.shape[:2]
        # the image is sampled bicubic and the mask bilinear: on smooth content they differ only slightly
        assert float((m - out[..., ch]).abs().mean()) < 0.01


@given(st.integers(8, 40), st.integers(8, 40), SEED)
def test_full_frame_corners_leave_a_mask_unchanged(h, w, seed):
    mask = (torch.rand(h, w, generator=torch.Generator().manual_seed(seed)) > 0.5).float()
    _, info = P.warp(torch.rand(h, w, 3), P.FULL, "auto (average edge lengths)", masks=[mask])
    assert torch.allclose(info["masks"][0], mask, atol=1e-5)


def test_a_smaller_mask_is_stretched_to_the_image_first():
    mask = torch.zeros(20, 30)
    mask[:, :15] = 1
    _, info = P.warp(torch.rand(40, 60, 3), P.FULL, "auto (average edge lengths)", masks=[mask])
    out = info["masks"][0]
    assert out.shape == (40, 60)
    assert bool((out[:, :28] > 0.99).all()) and bool((out[:, 32:] < 0.01).all())
    assert torch.equal(out, P.warp(torch.rand(40, 60, 3), P.FULL, "auto (average edge lengths)",
                                   masks=[P.fit_mask(mask, 40, 60)])[1]["masks"][0])


def test_a_mask_stays_within_zero_and_one():
    mask = torch.zeros(50, 50)
    mask[10:40, 10:40] = 1
    corners = P.order_corners([[0.1, 0.05], [0.9, 0.15], [0.95, 0.9], [0.05, 0.95]])
    _, info = P.warp(torch.rand(50, 50, 3), corners, margin=0.2, masks=[mask * 1.5 - 0.2])
    m = info["masks"][0]
    assert float(m.min()) >= 0 and float(m.max()) <= 1 and float(m.max()) == 1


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


def scene(W, H, quad, bg, print_lo=0.25, print_hi=0.75, seed=0, card=None, inner=None, ss=4):
    """A W x H scan: a textured print with pixel corners `quad` (TL TR BR BL) on a flat `bg`, edges anti-aliased.

    With card (a flat color), the quad is a card mount instead, and the print fills `inner`, given in the card's
    own 0..1 coordinates, so it follows the card's perspective.
    """
    def coverage(q):
        ys, xs = torch.meshgrid((torch.arange(H * ss) + 0.5) / ss, (torch.arange(W * ss) + 0.5) / ss, indexing="ij")
        inside = torch.ones(H * ss, W * ss, dtype=torch.bool)
        for k in range(4):
            (ax, ay), (bx, by) = q[k], q[(k + 1) % 4]
            inside &= (bx - ax) * (ys - ay) - (by - ay) * (xs - ax) >= 0
        return torch.nn.functional.avg_pool2d(inside[None, None].float(), ss)[0, 0, ..., None]

    def mix(img, q, fill):
        c = coverage(q)
        return img * (1 - c) + fill * c

    out = torch.tensor(bg).expand(H, W, 3)
    photo = texture(H, W, seed, print_lo, print_hi)
    if card is None:
        return mix(out, quad, photo)
    out = mix(out, quad, torch.tensor(card))
    Hm = P.homography(P.FULL, quad)
    q = [Hm @ torch.tensor([u, v, 1.0], dtype=torch.float64) for u, v in inner]
    return mix(out, [[float(p[0] / p[2]), float(p[1] / p[2])] for p in q], photo), [[float(p[0] / p[2]), float(p[1] / p[2])] for p in q]


def corner_error(found, quad, W, H):
    return max(math.hypot(fx * W - qx, fy * H - qy) for (fx, fy), (qx, qy) in zip(found, quad))


SCANS = [
    (1200, 900, [[150, 120], [1010, 95], [1050, 800], [170, 830]], [0.93, 0.93, 0.92]),        # skewed on a white lid
    (1200, 900, [[300, 80], [1000, 160], [900, 820], [200, 740]], [0.05, 0.05, 0.06]),          # rotated 8 deg on black
    (900, 1200, [[120, 200], [780, 150], [700, 1050], [180, 1100]], [0.45, 0.55, 0.65]),        # keystoned on blue
    (1600, 1000, [[400, 300], [1300, 260], [1290, 800], [420, 820]], [0.6, 0.6, 0.6]),          # small, gray table
    (640, 480, [[40, 40], [600, 40], [600, 440], [40, 440]], [0.9, 0.88, 0.85]),                # square on
]


@pytest.mark.parametrize("W, H, quad, bg", SCANS)
def test_find_print_recovers_the_corners(W, H, quad, bg):
    found = P.find_print(scene(W, H, quad, bg, seed=W + H))
    assert found["corners"] is not None, found["reason"]
    assert found["confidence"] >= P.MIN_FIT
    assert corner_error(found["corners"], quad, W, H) < 1.0


def test_find_print_keeps_a_bowed_edge_inside_the_crop():
    x = torch.arange(800) + 0.5
    y = torch.arange(600)[:, None] + 0.5
    top = 80 + 2 * torch.exp(-((x - 400) / 50) ** 2)
    print_mask = (x >= 100) & (x < 700) & (y >= top) & (y < 520)
    found = P.find_print(print_mask.float()[..., None].expand(-1, -1, 3))
    assert found["corners"] is not None, found["reason"]
    for _, cy in found["corners"][:2]:
        assert abs(cy * 600 - 82) < 0.5


@pytest.mark.parametrize("inside_mount", [False, True])
@pytest.mark.parametrize("stained", [False, True], ids=["thin cream trim", "stained white trim"])
def test_find_print_with_an_unreliable_background_ring(inside_mount, stained):
    W, H = 600, 800
    if stained:
        quad = [[35, 40], [565, 44], [566, 760], [34, 758]]
        img = scene(W, H, quad, [0.97] * 3)
        img[:48, 240:274] *= 0.8  # a stain connects the photo to the edge of the scan
    else:
        quad = [[19, 15], [595, 14], [593, 790], [18, 791]]
        img = scene(W, H, quad, [0.96, 0.91, 0.82])
    found = P.find_print(img, inside_mount)
    assert found["corners"] is not None, found["reason"]
    assert corner_error(found["corners"], quad, W, H) < 1.5


@pytest.mark.parametrize("inside_mount", [False, True])
def test_find_print_with_pale_sky_against_white_trim(inside_mount):
    W, H = 640, 420
    img = torch.full((H, W, 3), 0.96)
    img[120:, 40:] = texture(H - 120, W - 40, 4, 0.15, 0.65)
    # Only the left and top margins remain. The sky fades toward the right.
    x = torch.arange(W - 40)
    sky = torch.arange(120)[:, None] >= 36 - x / 240
    img[:120, 40:] -= (sky * (0.04 - 0.026 * x / (W - 40)))[..., None]
    img += 0.008 * torch.randn(img.shape, generator=torch.Generator().manual_seed(2))
    found = P.find_print(img, inside_mount)
    assert found["corners"] is not None, found["reason"]
    assert corner_error(found["corners"], [[40, 36], [W, 34], [W, H], [40, H]], W, H) < 1.5


@pytest.mark.parametrize("inside_mount", [False, True])
@pytest.mark.parametrize("turns", range(4))
def test_find_print_keeps_unbordered_sides_and_skips_a_dark_rim(inside_mount, turns):
    W, H = 420, 600
    img = torch.full((H, W, 3), 0.12)
    img[:76] = 0.97
    img[82:, :W - 7] = texture(H - 82, W - 7, 17, 0.45, 0.85)
    img[:76, 96] = 0.5  # hair on the scanner
    found = P.find_print(torch.rot90(img, turns), inside_mount)
    assert found["corners"] is not None, found["reason"]
    quad = [[0, 82], [W - 7, 82], [W - 7, H], [0, H]]
    for _ in range(turns):
        quad = P.order_corners([[y, W - x] for x, y in quad])
        W, H = H, W
    assert corner_error(found["corners"], quad, W, H) < 1.0


@given(st.floats(-0.25, 0.25), st.floats(0.0, 0.08), st.floats(0.5, 0.95), SEED)
@example(angle=0.109375, keystone=0.0, lightness=0.6875, seed=1000000)  # texture mimics the top edge
@settings(max_examples=12)
def test_find_print_recovers_a_rotated_keystoned_print(angle, keystone, lightness, seed):
    W, H = 1000, 800
    c, s = math.cos(angle), math.sin(angle)
    half = [[-300 * (1 - keystone), -220], [300 * (1 - keystone), -220], [300, 220], [-300, 220]]
    quad = [[500 + x * c - y * s, 400 + x * s + y * c] for x, y in half]
    found = P.find_print(scene(W, H, quad, [lightness] * 3, seed=seed,
                               print_lo=0.0 if lightness > 0.7 else 0.6, print_hi=0.4 if lightness > 0.7 else 1.0))
    assert found["corners"] is not None, found["reason"]
    assert corner_error(found["corners"], quad, W, H) < 1.0


def test_photo_inside_mount_finds_the_photo_and_print_mode_the_card():
    W, H = 1000, 1300
    card = [[140, 90], [880, 120], [860, 1220], [110, 1190]]
    img, photo = scene(W, H, card, [0.45, 0.5, 0.55], 0.55, 0.95, card=[0.55, 0.47, 0.33],
                       inner=[[0.07, 0.06], [0.93, 0.06], [0.93, 0.8], [0.07, 0.8]])
    found = P.find_print(img, inside_mount=True)
    assert found["corners"] is not None, found["reason"]
    assert corner_error(found["corners"], photo, W, H) < 1.0
    assert corner_error(P.find_print(img)["corners"], card, W, H) < 1.0


def test_photo_inside_mount_without_a_photo_uses_the_card():
    W, H = 1000, 1300
    card = [[140, 90], [880, 120], [860, 1220], [110, 1190]]
    img = scene(W, H, card, [0.45, 0.5, 0.55], 0.55, 0.57)   # a card with no photo on it to speak of
    found = P.find_print(img, inside_mount=True)
    assert corner_error(found["corners"], card, W, H) < 1.0
    assert "card's corners" in found["reason"]


def no_print(img):
    found = P.find_print(img)
    assert found["corners"] is None and found["confidence"] < P.MIN_FIT and found["reason"]
    mount = P.find_print(img, inside_mount=True)
    assert mount["corners"] is None and mount["reason"]
    return found["reason"]


def test_a_white_print_on_a_white_lid_falls_back():
    quad = [[150, 120], [1010, 95], [1050, 800], [170, 830]]
    img = scene(1200, 900, quad, [0.93, 0.93, 0.92], 0.9, 0.97) + 0.01 * torch.randn(900, 1200, 3, generator=torch.Generator().manual_seed(1))
    no_print(img.clamp(0, 1))


@pytest.mark.parametrize("img", [torch.full((600, 800, 3), 0.5), torch.zeros(600, 800, 3), torch.ones(64, 48, 3),
                                 torch.rand(600, 800, 3, generator=torch.Generator().manual_seed(0))],
                         ids=["flat", "black", "tiny white", "noise"])
def test_an_empty_or_noisy_image_falls_back(img):
    no_print(img)


def test_a_photo_cropped_to_its_edges_falls_back():
    assert no_print(texture(900, 700, 3)) == "no flat background around the edges"


def test_one_straight_transition_does_not_establish_a_print():
    img = texture(500, 400, 2)
    img[:60] = 0.95  # a bright sky above a horizon
    no_print(img)


def test_faint_edges_alone_do_not_establish_a_print():
    img = torch.full((420, 640, 3), 0.96)
    img[36:, 40:] = 0.93
    no_print(img)


def test_a_print_running_off_the_frame_falls_back():
    img = scene(1000, 800, [[300, -20], [700, -20], [700, 600], [300, 600]], [0.9, 0.9, 0.9], seed=5)
    assert "edge of the frame" in no_print(img)


def test_found_corners_are_stored_like_the_editor_stores_them():
    found = P.find_print(scene(*SCANS[0]))["corners"]
    assert found == P.parse_corners(json.dumps(found))
    assert all(v == round(v, 5) for p in found for v in p)


def test_source_file_names_the_file_the_image_comes_straight_from():
    # an API prompt as ComfyUI passes it: the editor compares the name with Load Image's image widget
    prompt = {"2": {"class_type": "LoadImage", "inputs": {"image": "scans/lid 1.jpg [input]"}},
              "4": {"class_type": "PhotoFinishPerspectiveCorrect", "inputs": {"image": ["2", 0]}},
              "5": {"class_type": "ImageScale", "inputs": {"image": ["2", 0]}},
              "7": {"class_type": "PhotoFinishPerspectiveCorrect", "inputs": {"image": ["5", 0]}},
              "8": {"class_type": "LoadImage", "inputs": {"image": ["9", 0]}},
              "10": {"class_type": "PhotoFinishPerspectiveCorrect", "inputs": {"image": ["8", 0]}}}
    assert P.source_file(prompt, "4") == "scans/lid 1.jpg [input]"
    assert P.source_file(prompt, "7") is None   # through another node
    assert P.source_file(prompt, "10") is None  # the file name comes from a link
    assert P.source_file(prompt, "11") is None
    assert P.source_file(None, "4") is None


@pytest.mark.skipif(not torch.cuda.is_available(), reason="needs a GPU, where ComfyUI runs Perspective Correct")
@pytest.mark.parametrize("inside_mount", [False, True])
def test_find_print_runs_on_the_gpu(inside_mount):
    W, H, quad, bg = SCANS[0]
    img = scene(W, H, quad, bg)
    on_cpu, on_gpu = P.find_print(img, inside_mount), P.find_print(img.cuda(), inside_mount)
    assert on_gpu["reason"] == on_cpu["reason"]
    assert corner_error(on_gpu["corners"], [[x * W, y * H] for x, y in on_cpu["corners"]], W, H) < 0.05


def test_cropped_card_with_uneven_mount():
    card = (0.7 + torch.linspace(-0.03, 0.03, 1000)[:, None, None]).expand(-1, 800, 3).clone()
    card[100:820, 80:720] = 0.2 + 0.15 * torch.rand(720, 640, 3, generator=torch.Generator().manual_seed(0))
    found = P.find_print(card, inside_mount=True)
    assert found["corners"] is not None
    assert found["corners"][0] == pytest.approx([0.1, 0.1], abs=0.01)
