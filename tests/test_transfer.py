import json

import pytest
import torch
import torch.nn.functional as F
from hypothesis import given, strategies as st

from images import SEED, TINT, same_lightness, texture, tint
from photo_finish import color as C, faceid, transfer as T


@pytest.fixture(scope="module", autouse=True)
def no_faces():
    """The face detector needs model weights; these tests are about the damage mask, not faces."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(faceid, "detect", lambda img, **kw: [])
        yield


def bw_photo(h, w, seed):
    return texture(h, w, seed, lo=0.15, hi=0.85, gray=True)


SIZE = st.integers(48, 128)


@given(SIZE, SIZE, SEED, TINT)
def test_a_tinted_black_and_white_photo_comes_back_as_the_tint(h, w, seed, ab):
    original = bw_photo(h, w, seed)
    colorized = tint(original, *ab)
    out, mask, info = T.color_only(original, colorized)
    assert mask is None
    assert info["region"] == (0, 0, w, h) and info["shift_px"] == (0, 0)
    assert torch.allclose(out, colorized, atol=2 / 255)


@given(SIZE, SIZE, SEED)
def test_lightness_comes_from_the_original(h, w, seed):
    original = texture(h, w, seed)
    out, _, _ = T.color_only(original, original)
    L_in, L_out = C.srgb_to_oklab(original)[..., 0], C.srgb_to_oklab(out)[..., 0]
    assert same_lightness(L_in, L_out, tol=0.01).all()


@given(st.integers(96, 128), st.integers(96, 128), SEED, st.integers(-2, 2), st.integers(-2, 2), TINT)
def test_a_center_crop_is_found_where_it_was_cut(H, W, seed, dy, dx, ab):
    original = bw_photo(H, W, seed)
    h, w = H - 16, W - 16                       # a crop to multiples of 16, slightly off center
    y0, x0 = 8 + dy, 8 + dx
    colorized = tint(original[y0:y0 + h, x0:x0 + w], *ab)
    out, _, info = T.color_only(original, colorized)
    assert info["fit"] == "center crop"
    assert info["region"] == (x0, y0, w, h)
    assert torch.allclose(out, colorized, atol=2 / 255)


@given(SIZE, SIZE, SEED, st.sampled_from([1.0, 0.75, 0.5]), st.sampled_from([0.0, 1.0]), TINT)
def test_output_fits_the_matched_region(H, W, seed, scale, remove_damage, ab):
    original = texture(H, W, seed)
    h, w = max(16, round(H * scale)), max(16, round(W * scale))
    small = F.interpolate(original.permute(2, 0, 1)[None], size=(h, w), mode="area")[0].permute(1, 2, 0)
    out, mask, info = T.color_only(original, tint(small, *ab), remove_damage=remove_damage)
    x, y, rw, rh = info["region"]
    assert 0 <= x and 0 <= y and x + rw <= W and y + rh <= H
    assert out.shape == (rh, rw, 3) and torch.isfinite(out).all() and 0 <= out.min() and out.max() <= 1
    if remove_damage:
        assert mask.shape == (rh, rw) and 0 <= mask.min() and mask.max() <= 1


@given(SIZE, SIZE, SEED, TINT)
def test_damage_removal_changes_nothing_when_nothing_was_repaired(h, w, seed, ab):
    original = bw_photo(h, w, seed)
    colorized = tint(original, *ab)
    plain, _, _ = T.color_only(original, colorized)
    out, mask, info = T.color_only(original, colorized, remove_damage=1.0)
    assert mask.max() < 0.01 and info["damaged"] == 0
    assert torch.allclose(out, plain, atol=1e-4)


@given(st.integers(96, 160), st.integers(96, 160), SEED, TINT, st.data())
def test_specks_the_colorizer_removed_are_taken_from_it(h, w, seed, ab, data):
    clean = bw_photo(h, w, seed)
    original = clean.clone()
    specks = data.draw(st.lists(st.tuples(st.integers(8, h - 11), st.integers(8, w - 11)), min_size=1, max_size=4,
                                unique_by=lambda p: (p[0] // 12, p[1] // 12)))
    for y, x in specks:                          # dark 3 x 3 dust specks
        original[y:y + 3, x:x + 3] = (original[y:y + 3, x:x + 3] - 0.4).clamp(min=0)
    colorized = tint(clean, *ab)
    out, mask, _ = T.color_only(original, colorized, remove_damage=1.0)
    L_out, L_col = C.srgb_to_oklab(out)[..., 0], C.srgb_to_oklab(colorized)[..., 0]
    # what matters is that the speck is gone. The mask needn't flag it: on a dark dot of its own size the speck
    # counts as detail both images share, and then the colorized base already covers it
    for y, x in specks:
        assert abs(float(L_out[y + 1, x + 1] - L_col[y + 1, x + 1])) < 0.05


@given(SIZE, SIZE, SEED, st.sampled_from([1.0, 0.5]), TINT, st.floats(0.5, 2.0))
def test_damage_removal_only_moves_toward_the_colorized_result(h, w, seed, scale, ab, sensitivity):
    original = texture(h, w, seed)
    small = F.interpolate(original.permute(2, 0, 1)[None], scale_factor=scale, mode="area")[0].permute(1, 2, 0)
    colorized = tint(small, *ab)
    plain, _, _ = T.color_only(original, colorized)
    fixed, _, _ = T.color_only(original, colorized, remove_damage=sensitivity)
    L_col = F.interpolate(C.srgb_to_oklab(colorized)[..., 0][None, None], size=plain.shape[:2], mode="bicubic",
                          align_corners=False)[0, 0]
    L_plain, L_fixed = C.srgb_to_oklab(plain)[..., 0], C.srgb_to_oklab(fixed)[..., 0]
    assert ((L_fixed - L_col).abs() <= (L_plain - L_col).abs() + 2e-3).all()


@given(SIZE, SIZE, SEED, TINT, st.booleans())
def test_no_color_gives_neutral_gray_with_the_same_lightness(h, w, seed, ab, remove_damage):
    original = bw_photo(h, w, seed)
    colorized = tint(original, *ab)
    sens = 1.0 if remove_damage else 0.0
    out, _, _ = T.color_only(original, colorized, remove_damage=sens)
    gray, _, _ = T.color_only(original, colorized, remove_damage=sens, keep_color=False)
    lab = C.srgb_to_oklab(gray)
    assert lab[..., 1:].abs().max() < 2e-3
    assert torch.allclose(lab[..., 0], C.srgb_to_oklab(out)[..., 0], atol=2e-3)


def specked(h, w, seed):
    """A black-and-white photo with dark dust specks, and the clean version a repair would give."""
    clean = bw_photo(h, w, seed)
    original = clean.clone()
    for y in range(10, h - 12, 17):
        for x in range(10, w - 12, 19):
            original[y:y + 3, x:x + 3] = (original[y:y + 3, x:x + 3] - 0.4).clamp(min=0)
    return original, clean


def rect(H, W, y0, x0, y1, x1):
    m = torch.zeros(H, W)
    m[max(0, y0):max(0, y1), max(0, x0):max(0, x1)] = 1
    return m


def L_of(img):
    return C.srgb_to_oklab(img)[..., 0]


@given(st.integers(64, 128), st.integers(64, 128), SEED, TINT, st.sampled_from([0.0, 1.0]))
def test_empty_masks_change_nothing(h, w, seed, ab, remove_damage):
    original, clean = specked(h, w, seed)
    colorized = tint(clean, *ab)
    out, mask, info = T.color_only(original, colorized, remove_damage=remove_damage)
    for empty in (None, torch.zeros(h, w), torch.zeros(64, 64)):   # Load Image gives a 64 x 64 empty mask
        out2, mask2, info2 = T.color_only(original, colorized, remove_damage=remove_damage,
                                          repair_mask=empty, protect_mask=empty)
        assert torch.equal(out, out2)
        assert (mask is None and mask2 is None) or torch.equal(mask, mask2)
        notes = info2.pop("mask_notes")
        assert notes == ({} if empty is None else {"repair_mask": "empty", "protect_mask": "empty"})
        assert {k: v for k, v in info.items() if k != "mask_notes"} == info2


@given(st.integers(64, 128), st.integers(64, 128), SEED, TINT)
def test_a_full_protect_mask_keeps_the_original_detail_everywhere(h, w, seed, ab):
    original, clean = specked(h, w, seed)
    colorized = tint(clean, *ab)
    plain, _, _ = T.color_only(original, colorized)
    full = torch.ones(h, w)
    for repair in (None, full):
        out, mask, info = T.color_only(original, colorized, remove_damage=1.0, repair_mask=repair, protect_mask=full)
        assert mask.max() == 0 and info["damaged"] == 0 and info["protected"] == 1
        assert torch.allclose(out, plain, atol=1e-6)


@given(SIZE, SIZE, SEED, st.sampled_from([1.0, 0.5]), TINT, st.sampled_from([0.0, 1.0]))
def test_a_full_repair_mask_takes_the_colorized_lightness(H, W, seed, scale, ab, remove_damage):
    original = texture(H, W, seed)
    h, w = max(16, round(H * scale)), max(16, round(W * scale))
    colorized = tint(F.interpolate(original.permute(2, 0, 1)[None], size=(h, w), mode="area")[0].permute(1, 2, 0), *ab)
    out, mask, info = T.color_only(original, colorized, remove_damage=remove_damage, repair_mask=torch.ones(H, W))
    assert info["damaged"] == 1 and info["repair"] == 1
    L_col = F.interpolate(L_of(colorized)[None, None], size=out.shape[:2], mode="bicubic", align_corners=False)[0, 0]
    assert same_lightness(L_of(out), L_col).all()


@given(st.integers(40, 80), st.integers(100, 160), SEED, st.sampled_from(["stretch", "cover crop"]), st.data())
def test_masks_follow_the_matched_region(H, W, seed, how, data):
    original = texture(H, W, seed)
    if how == "stretch":                          # squeezed to a square
        src = original
    else:                                         # scaled to cover a square, then center-cropped
        x0 = (W - H) // 2
        src = original[:, x0:x0 + H]
    colorized = tint(F.interpolate(src.permute(2, 0, 1)[None], size=(48, 48), mode="area")[0].permute(1, 2, 0), 0.02, 0.01)
    plain, _, info = T.color_only(original, colorized)
    X0, Y0, rw, rh = info["region"]
    assert info["fit"] == how
    full, _, _ = T.color_only(original, colorized, repair_mask=torch.ones(H, W))
    # a repair rectangle drawn on the original, inside the matched region
    y0 = data.draw(st.integers(Y0, Y0 + rh - 12)); y1 = data.draw(st.integers(y0 + 10, Y0 + rh))
    x0 = data.draw(st.integers(X0, X0 + rw - 12)); x1 = data.draw(st.integers(x0 + 10, X0 + rw))
    out, mask, _ = T.color_only(original, colorized, repair_mask=rect(H, W, y0, x0, y1, x1))
    m = 3                                         # the feather's reach at this size, with a pixel to spare
    inside = rect(rh, rw, y0 - Y0, x0 - X0, y1 - Y0, x1 - X0).bool()
    outside = ~rect(rh, rw, y0 - Y0 - m, x0 - X0 - m, y1 - Y0 + m, x1 - X0 + m).bool()
    assert torch.allclose(out[inside], full[inside], atol=1e-5)
    assert torch.allclose(out[outside], plain[outside], atol=1e-5)
    assert (mask[inside] == 1).all() and (mask[outside] == 0).all()


@given(SIZE, SIZE, SEED)
def test_a_mask_drawn_at_another_size_is_stretched_to_the_original(H, W, seed):
    original = texture(H, W, seed)
    out, mask, info = T.color_only(original, tint(original, 0.02, 0.0), repair_mask=torch.ones(H // 2, W // 2 + 3))
    assert info["mask_notes"] == {"repair_mask": f"{W // 2 + 3}x{H // 2}"}
    assert mask.shape == (H, W) and (mask == 1).all()


@given(st.integers(64, 128), st.integers(64, 128), SEED, TINT, st.sampled_from([0.0, 1.0]))
def test_protect_mask_wins_over_repair_mask(h, w, seed, ab, remove_damage):
    original, clean = specked(h, w, seed)
    colorized = tint(clean, *ab)
    plain, _, _ = T.color_only(original, colorized)
    protect = rect(h, w, h // 4, w // 4, 3 * h // 4, 3 * w // 4)
    out, mask, info = T.color_only(original, colorized, remove_damage=remove_damage,
                                   repair_mask=torch.ones(h, w), protect_mask=protect)
    inside = protect.bool()
    assert (mask[inside] == 0).all() and torch.allclose(out[inside], plain[inside], atol=1e-6)
    assert (mask[~rect(h, w, h // 4 - 2, w // 4 - 2, 3 * h // 4 + 2, 3 * w // 4 + 2).bool()] == 1).all()


@given(SEED, st.integers(1, 6), st.sampled_from([0.0, 1.0]))
def test_a_thin_stroke_takes_full_effect_on_a_large_scan(seed, width, remove_damage):
    H, W = 600, 800                               # a feather of several pixels, wider than the stroke
    original = bw_photo(H, W, seed)
    colorized = tint(original, 0.02, 0.0)
    stroke = rect(H, W, 100, 400, 500, 400 + width)
    _, mask, info = T.color_only(original, colorized, detail_size=1.0, remove_damage=remove_damage, repair_mask=stroke)
    assert (mask[stroke.bool()] == 1).all() and info["repair"] > 0
    _, mask, _ = T.color_only(original, colorized, detail_size=1.0, remove_damage=remove_damage,
                              repair_mask=torch.ones(H, W), protect_mask=stroke)
    assert (mask[stroke.bool()] == 0).all()


def test_a_protected_face_is_not_taken_whole():
    h, w = 128, 128
    original, clean = specked(h, w, 7)
    colorized = tint(clean, 0.02, 0.02)
    face = {"box": (32.0, 32.0, 96.0, 96.0), "eyes": ((50.0, 55.0), (78.0, 55.0)), "score": 1.0}
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(faceid, "detect", lambda img, **kw: [face])
        repair = rect(h, w, 32, 32, 96, 96)               # most of the face drawn over: lost, taken whole
        _, mask, info = T.color_only(original, colorized, remove_damage=1.0, repair_mask=repair)
        assert info["faces_taken_whole"] == 1
        # protecting the eyes keeps them, though the rest of the face is still taken whole
        eyes = rect(h, w, 48, 44, 62, 84)
        _, mask, info = T.color_only(original, colorized, remove_damage=1.0, repair_mask=repair, protect_mask=eyes)
        assert info["faces_taken_whole"] == 1 and (mask[51:59, 47:81] == 0).all()
        # protecting the face counts it as intact: not lost, and nothing taken inside it
        _, mask, info = T.color_only(original, colorized, remove_damage=1.0, repair_mask=repair,
                                     protect_mask=rect(h, w, 28, 28, 100, 100))
        assert info["faces_taken_whole"] == 0 and (mask[32:96, 32:96] == 0).all()


def test_details_say_what_was_taken_from_the_colorized_image():
    h, w = 128, 128
    original, clean = specked(h, w, 7)
    colorized = tint(clean, 0.02, 0.02)
    face = {"box": (32.0, 32.0, 96.0, 96.0), "eyes": ((50.0, 55.0), (78.0, 55.0)), "score": 1.0}
    repair, protect = rect(h, w, 32, 32, 96, 96), rect(h, w, 0, 0, 16, 16)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(faceid, "detect", lambda img, **kw: [face])
        _, _, info = T.color_only(original, colorized, remove_damage=1.5, repair_mask=repair, protect_mask=protect)
    d = T.details(info, "print tone", 1.5)
    assert tuple(d) == T.DETAIL_KEYS and json.loads(json.dumps(d)) == d
    assert d["color"] == "print tone" and d["faces_taken_whole"] == 1 and not d["padding"] and d["fit"] == "stretch"
    for k in ("damaged", "repair", "protected", "match"):
        assert d[k] == round(info[k], 3) and 0 < d[k] <= 1
    # remove_damage off: no face was judged, so the count is unknown rather than 0
    _, _, info = T.color_only(original, colorized, repair_mask=repair)
    d = T.details(info, "colorized", 0.0)
    assert d["faces_taken_whole"] is None and d["damaged"] == d["repair"] > 0 and d["protected"] is None
    _, _, info = T.color_only(original, colorized)
    assert T.details(info, "none", 0.0)["damaged"] is None


def sepia(img, a0, a1, b0, b1):
    """img with a lightness-dependent tint added: a = a0 + a1 (L - 0.5), b likewise."""
    lab = C.srgb_to_oklab(img)
    d = lab[..., :1] - 0.5
    return C.oklab_to_srgb(torch.cat([lab[..., :1], lab[..., 1:2] + a0 + a1 * d, lab[..., 2:] + b0 + b1 * d], -1))


TONE = st.tuples(st.floats(-0.02, 0.02), st.floats(-0.03, 0.03), st.floats(-0.03, 0.03), st.floats(-0.04, 0.04))


@given(st.integers(64, 128), st.integers(64, 128), SEED, TONE, st.booleans())
def test_print_tone_recovers_the_prints_tint_by_lightness(h, w, seed, curve, cast):
    gray = bw_photo(h, w, seed)
    original = sepia(gray, *curve)
    # a black-and-white repair, neutral or with a cast of its own that mustn't matter
    colorized = tint(gray, 0.03, -0.02) if cast else gray
    out, _, info = T.color_only(original, colorized, color="print tone")
    lab = C.srgb_to_oklab(out)
    a0, a1, b0, b1 = curve
    d = lab[..., 0] - 0.5
    # the fit is per lightness bin: where the photo has lightness to fit on, the tint matches the curve
    ok = (lab[..., 0] - 0.5).abs() < 0.15
    assert ok.float().mean() > 0.3
    assert (lab[..., 1] - (a0 + a1 * d))[ok].abs().max() < 0.005
    assert (lab[..., 2] - (b0 + b1 * d))[ok].abs().max() < 0.005
    assert same_lightness(lab[..., 0], C.srgb_to_oklab(T.color_only(original, colorized, color="none")[0])[..., 0]).all()


@given(st.integers(64, 128), st.integers(64, 128), SEED, st.floats(0.0, 0.01))
def test_print_tone_keeps_a_neutral_print_neutral(h, w, seed, noise):
    gray = bw_photo(h, w, seed)
    g = torch.Generator().manual_seed(seed % 1000)
    lab = C.srgb_to_oklab(gray)
    lab = torch.cat([lab[..., :1], lab[..., 1:] + noise * (2 * torch.rand(h, w, 2, generator=g) - 1)], -1)
    original = C.oklab_to_srgb(lab)                  # gray, with chroma noise like a JPEG scan
    out, _, info = T.color_only(original, gray, color="print tone")
    assert C.srgb_to_oklab(out)[..., 1:].abs().max() < 2e-3
    assert info["print_tone"]["kind"] == "neutral"


@given(SEED, TONE)
def test_print_tone_ignores_a_stain_under_repair(seed, curve):
    h, w = 96, 96
    gray = bw_photo(h, w, seed)
    original = sepia(gray, *curve)
    original[:, :60] = tint(original[:, :60], 0.04, 0.06)       # a stain over most of the print
    repair = rect(h, w, 0, 0, h, 60)
    out, _, _ = T.color_only(original, gray, color="print tone", repair_mask=repair)
    lab = C.srgb_to_oklab(out)
    a0, a1, b0, b1 = curve
    d = lab[..., 0] - 0.5
    ok = (d.abs() < 0.15)
    assert (lab[..., 1] - (a0 + a1 * d))[ok].abs().max() < 0.006
    assert (lab[..., 2] - (b0 + b1 * d))[ok].abs().max() < 0.006


def test_keep_color_false_is_still_black_and_white():
    original = bw_photo(64, 64, 3)
    colorized = tint(original, 0.02, 0.02)
    a, _, _ = T.color_only(original, colorized, keep_color=False)
    b, _, _ = T.color_only(original, colorized, color="none")
    c, _, _ = T.color_only(original, colorized, 0.5, 1.0, 0.0, False)      # keep_color's old place
    assert torch.equal(a, b) and torch.equal(a, c)
    with pytest.raises(ValueError):
        T.color_only(original, colorized, color="sepia")


def test_print_tone_with_nothing_left_to_measure_is_neutral_and_says_so():
    original = sepia(bw_photo(64, 64, 5), 0.01, 0.0, 0.03, 0.0)
    out, _, info = T.color_only(original, bw_photo(64, 64, 5), color="print tone", repair_mask=torch.ones(64, 64))
    assert info["print_tone"]["kind"] == "unmeasured"
    assert C.srgb_to_oklab(out)[..., 1:].abs().max() < 2e-3


def test_a_split_tone_reports_both_tints():
    curve = torch.zeros(T.TONE_BINS, 2)
    curve[:8] = torch.tensor([0.035, 0.025])        # red-brown shadows
    curve[16:] = torch.tensor([-0.01, 0.01])        # greenish whites
    d = T.describe_print_tone(curve, [100] * T.TONE_BINS)
    assert d["kind"] == "split" and [p[0] for p in d["parts"]] == ["shadows", "highlights"]
    curve[16:] = torch.tensor([0.01, 0.03])         # warm throughout
    assert T.describe_print_tone(curve, [100] * T.TONE_BINS)["kind"] == "warm"


@given(SEED, TONE, st.sampled_from(["top", "left"]))
def test_print_tone_tints_a_padded_band_by_its_lightness(seed, curve, side):
    h, w = 96, 112
    gray = bw_photo(h, w, seed)
    original = sepia(gray, *curve)
    band = 12
    fill = torch.tensor([0.5, 0.5, 0.5])
    view = (slice(0, band), slice(None)) if side == "top" else (slice(None), slice(0, band))
    original[view] = fill                                        # Pad Image's flat gray
    colorized = gray.clone()
    colorized[view] = tint(gray, 0.05, 0.05)[view]               # the outpainted margin, in color
    out, _, info = T.color_only(original, colorized, color="print tone")
    assert info["padding"]
    lab = C.srgb_to_oklab(out)
    a0, a1, b0, b1 = curve
    d = lab[..., 0] - 0.5
    inner = (slice(0, band - 3), slice(None)) if side == "top" else (slice(None), slice(0, band - 3))
    ok = d[inner].abs() < 0.15
    assert (lab[..., 1][inner] - (a0 + a1 * d[inner]))[ok].abs().max() < 0.006
    assert (lab[..., 2][inner] - (b0 + b1 * d[inner]))[ok].abs().max() < 0.006


def padded(h, w, seed, sides, band=16):
    """A grainy scan padded with flat gray on `sides`, and a clean colorized result with a generated margin."""
    clean = bw_photo(h, w, seed)
    grain = 0.12 * (torch.rand(h, w, 1, generator=torch.Generator().manual_seed(seed % 997)) - 0.5)
    original = (clean + grain).clamp(0, 1).expand(h, w, 3).contiguous()
    colorized = tint(clean, 0.02, 0.01)
    views = {"top": (slice(0, band), slice(None)), "bottom": (slice(h - band, h), slice(None)),
             "left": (slice(None), slice(0, band)), "right": (slice(None), slice(w - band, w))}
    for s in sides:
        original[views[s]] = 0.5
    return original, colorized


def hf_rows(img):
    """Mean high-frequency energy of each row of OKLab L."""
    L = L_of(img)
    smooth = T._box(L[None], 1)[0]
    return (L - smooth).abs().mean(1)


@given(SEED, st.sampled_from([0.0, 1.0]))
def test_no_padding_means_no_edge_fade(seed, remove_damage):
    original, colorized = padded(96, 96, seed, ())
    a, ma, ia = T.color_only(original, colorized, remove_damage=remove_damage)
    b, mb, ib = T.color_only(original, colorized, remove_damage=remove_damage, edge_transition=3.0)
    assert torch.equal(a, b) and ib["edge"] is None
    assert (ma is None and mb is None) or torch.equal(ma, mb)


@given(SEED, st.sampled_from([10.0, 20.0]))
def test_texture_rises_smoothly_from_a_padded_edge(seed, pct):
    h, w, band = 160, 128, 16
    original, colorized = padded(h, w, seed, ("top",), band)
    plain, _, _ = T.color_only(original, colorized)
    out, _, info = T.color_only(original, colorized, edge_transition=pct)
    width = info["edge"]["px"]
    assert info["edge"]["sides"] == ["top"] and width == round(pct / 100 * w)
    # the opposite, unpadded edge is untouched
    assert torch.equal(out[band + width + 1:], plain[band + width + 1:])
    # the scan's grain comes back gradually over the transition: weak at the edge, full beyond, rising in between.
    # Measured above the clean colorized image's own fine detail.
    base = hf_rows(T.color_only(original, colorized, original_detail=0.0)[0])
    e, full = hf_rows(out) - base, hf_rows(plain) - base
    rel = (e / full)[band + 2:band + width + 1]
    assert rel[0] < 0.35 and rel[-1] > 0.9
    win = torch.nn.functional.avg_pool1d(rel[None, None], 5, 1)[0, 0]      # rows are noisy; compare a running mean
    assert (win[1:] >= win[:-1] - 0.08).all()


@given(SEED, st.sampled_from([10.0, 20.0]))
def test_edge_fade_and_damage_removal_combine_without_overshoot(seed, pct):
    h, w, band = 128, 128, 16
    original, colorized = padded(h, w, seed, ("left",), band)
    plain, plain_mask, _ = T.color_only(original, colorized, remove_damage=1.0)
    out, mask, info = T.color_only(original, colorized, remove_damage=1.0, edge_transition=pct)
    assert torch.equal(mask, plain_mask)               # the damage output is still only damage
    L_col = F.interpolate(L_of(colorized)[None, None], size=out.shape[:2], mode="bicubic", align_corners=False)[0, 0]
    # the stronger of the two pulls wins, so lightness moves toward the colorized image and never past it
    assert ((L_of(out) - L_col).abs() <= (L_of(plain) - L_col).abs() + 2e-3).all()


@given(SEED, st.sets(st.sampled_from(["top", "bottom", "left", "right"]), min_size=1))
def test_only_padded_sides_fade(seed, sides):
    h, w, band = 128, 128, 16
    original, colorized = padded(h, w, seed, sides, band)
    plain, _, _ = T.color_only(original, colorized)
    out, _, info = T.color_only(original, colorized, edge_transition=10.0)
    assert set(info["edge"]["sides"]) == sides
    reach = band + info["edge"]["px"] + 1
    untouched = torch.ones(h, w, dtype=torch.bool)
    for s in sides:
        untouched[{"top": (slice(0, reach), slice(None)), "bottom": (slice(h - reach, h), slice(None)),
                   "left": (slice(None), slice(0, reach)), "right": (slice(None), slice(w - reach, w))}[s]] = False
    assert torch.equal(out[untouched], plain[untouched])


@given(SEED, st.sampled_from([0.0, 1.0]))
def test_protect_mask_stops_the_edge_fade(seed, remove_damage):
    h, w, band = 128, 128, 16
    original, colorized = padded(h, w, seed, ("top",), band)
    protect = rect(h, w, band, 40, band + 30, 90)
    plain, _, _ = T.color_only(original, colorized, remove_damage=remove_damage, protect_mask=protect)
    out, _, _ = T.color_only(original, colorized, remove_damage=remove_damage, protect_mask=protect, edge_transition=15.0)
    inside = (slice(band + 3, band + 30), slice(43, 87))   # clear of the 0.4% padding feather
    assert torch.allclose(out[inside], plain[inside], atol=1e-6)
    assert not torch.allclose(out[band + 3:band + 10, :30], plain[band + 3:band + 10, :30], atol=1e-3)


def test_a_face_at_a_padded_edge_keeps_the_scan():
    ramp, kept = T.edge_ramp((100, 100), {"top": 10}, 20, [{"box": (40.0, 12.0, 60.0, 36.0)}, {"box": (40.0, 70.0, 60.0, 90.0)}])
    assert kept == 1                                 # the face far from the edge doesn't count
    assert ramp[10, 5] == 1 and ramp[10, 50] == 0 and ramp[40, 5] == 0


def test_a_face_taken_whole_at_a_padded_edge_is_not_also_kept():
    h, w, band = 128, 128, 16
    original, colorized = padded(h, w, 3, ("top",), band)
    face = {"box": (40.0, band + 2.0, 80.0, band + 42.0), "eyes": ((52.0, band + 16.0), (68.0, band + 16.0)), "score": 1.0}
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(faceid, "detect", lambda img, **kw: [face])
        repair = rect(h, w, band, 36, band + 46, 84)       # the whole face drawn over: taken whole
        _, _, info = T.color_only(original, colorized, remove_damage=1.0, repair_mask=repair, edge_transition=15.0)
        assert info["faces_taken_whole"] == 1 and info["edge"]["faces_kept"] == 0
        _, _, info = T.color_only(original, colorized, remove_damage=1.0, edge_transition=15.0)
        assert info["faces_taken_whole"] == 0 and info["edge"]["faces_kept"] == 1


def test_protection_applies_once_when_a_face_is_taken_whole():
    h, w = 128, 128
    original, clean = specked(h, w, 7)
    colorized = tint(clean, 0.02, 0.02)
    face = {"box": (48.0, 48.0, 112.0, 112.0), "eyes": ((66.0, 70.0), (94.0, 70.0)), "score": 1.0}
    corner = rect(h, w, 0, 0, 32, 32)
    protect = 0.4 * rect(h, w, 0, 0, 40, 40)                # partly protected, far from the face
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(faceid, "detect", lambda img, **kw: [face])
        _, kept, info = T.color_only(original, colorized, remove_damage=1.0, repair_mask=corner, protect_mask=protect)
        assert info["faces_taken_whole"] == 0
        _, mask, info = T.color_only(original, colorized, remove_damage=1.0, protect_mask=protect,
                                     repair_mask=torch.maximum(corner, rect(h, w, 48, 48, 112, 112)))
        assert info["faces_taken_whole"] == 1
    assert torch.allclose(mask[8:20, 8:20], kept[8:20, 8:20], atol=1e-5)   # 0.6 in both, not 0.36 once a face is lost


def test_a_face_taken_whole_can_tip_its_damaged_neighbor_over_as_before():
    # faces are judged in order, each on the mask with the earlier lost faces' ellipses in it (as in 0.3.1)
    h, w = 128, 160
    original = bw_photo(h, w, 5)
    colorized = tint(original, 0.02, 0.02)
    a = {"box": (20.0, 40.0, 60.0, 80.0), "eyes": ((32.0, 55.0), (48.0, 55.0)), "score": 1.0}
    b = {"box": (62.0, 40.0, 102.0, 80.0), "eyes": ((74.0, 55.0), (90.0, 55.0)), "score": 1.0}
    near_half_of_b = rect(h, w, 40, 84, 80, 102)               # under half of b's box, on the side away from a
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(faceid, "detect", lambda img, **kw: [a, b])
        _, _, info = T.color_only(original, colorized, remove_damage=1.0, repair_mask=near_half_of_b)
        assert info["faces_taken_whole"] == 0
        _, _, info = T.color_only(original, colorized, remove_damage=1.0,
                                  repair_mask=torch.maximum(near_half_of_b, rect(h, w, 40, 20, 80, 60)))
        assert info["faces_taken_whole"] == 2                    # a's ellipse reaches into b, so b goes too


def test_a_protect_mask_over_every_padded_side_cancels_the_fade_and_says_so():
    h, w, band = 128, 128, 16
    original, colorized = padded(h, w, 3, ("top",), band)
    _, _, info = T.color_only(original, colorized, edge_transition=15.0)
    assert info["edge"]["active"]
    _, _, info = T.color_only(original, colorized, edge_transition=15.0, protect_mask=torch.ones(h, w))
    assert info["edge"] is not None and not info["edge"]["active"]
