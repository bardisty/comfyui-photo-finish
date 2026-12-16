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
