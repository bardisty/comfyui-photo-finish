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
