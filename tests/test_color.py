import torch
from hypothesis import given, strategies as st
from hypothesis.extra import numpy as hnp

from images import HUE_VISIBLE, same_lightness
from photo_finish import color as C

CHANNEL = st.floats(0, 1, width=32)


@st.composite
def images(draw, dtype=torch.float32):
    """Small sRGB images: pure noise, or a base color with a little variation (a print with a cast)."""
    h, w = draw(st.integers(1, 12)), draw(st.integers(1, 12))
    if draw(st.booleans()):
        a = draw(hnp.arrays("float32", (h, w, 3), elements=CHANNEL))
        return torch.from_numpy(a).to(dtype)
    base = torch.tensor([draw(CHANNEL) for _ in range(3)])
    spread = draw(st.floats(0, 0.3))
    noise = torch.rand(h, w, 3, generator=torch.Generator().manual_seed(draw(st.integers(0, 2**32 - 1))))
    return (base + (noise - 0.5) * spread).clamp(0, 1).to(dtype)


@st.composite
def gray_images(draw):
    h, w = draw(st.integers(1, 12)), draw(st.integers(1, 12))
    v = torch.from_numpy(draw(hnp.arrays("float32", (h, w, 1), elements=CHANNEL)))
    return v.expand(h, w, 3).contiguous()


def lab_of(img):
    return C.srgb_to_oklab(img.double())


def assert_valid(out, img):
    assert out.shape == img.shape
    assert torch.isfinite(out).all()
    assert out.min() >= 0 and out.max() <= 1


@given(images(torch.float64))
def test_srgb_to_linear_and_back(img):
    assert torch.allclose(C.linear_to_srgb(C.srgb_to_linear(img)), img, atol=1e-9)


@given(images(torch.float64))
def test_oklab_and_back(img):
    assert torch.allclose(C.oklab_to_srgb(C.srgb_to_oklab(img)), img, atol=1e-5)   # the matrices have 10 digits


LAB = st.tuples(st.floats(-0.2, 1.2), st.floats(-0.5, 0.5), st.floats(-0.5, 0.5))


@given(st.lists(LAB, min_size=1, max_size=64))
def test_gamut_mapping_keeps_lightness_and_hue(values):
    lab = torch.tensor(values, dtype=torch.float64)
    rgb = C.oklab_to_linear_in_gamut(lab)
    assert rgb.min() >= 0 and rgb.max() <= 1
    back = C.linear_to_oklab(rgb)
    assert same_lightness(back[:, 0], lab[:, 0].clamp(0, 1)).all()
    c_in, c_out = C.chroma(lab), C.chroma(back)
    assert (c_out <= c_in + 2e-3).all()
    sure = (c_out > 0.02) & (c_in > 0.02) & (back[:, 0] > HUE_VISIBLE)
    cross = lab[:, 1] * back[:, 2] - lab[:, 2] * back[:, 1]  # sine of the hue shift, scaled by both chromas
    dot = lab[:, 1] * back[:, 1] + lab[:, 2] * back[:, 2]
    assert ((cross.abs() / (c_in * c_out) < 0.03) & (dot > 0))[sure].all()


@given(images())
def test_color_balance_output_is_a_valid_image(img):
    out, info = C.color_balance(img)
    assert_valid(out, img)
    assert all(1 / 1.25 - 1e-6 <= g <= 1.25 + 1e-6 for g in info["gains"])


@given(gray_images(), st.floats(0, 1))
def test_color_balance_leaves_gray_alone(img, strength):
    out, info = C.color_balance(img, strength=strength)
    assert torch.allclose(out, img, atol=1e-4)


@given(images())
def test_color_balance_at_strength_zero_changes_nothing(img):
    out, _ = C.color_balance(img, strength=0.0)
    assert torch.allclose(out, img, atol=1e-4)


@given(images(), st.floats(0, 1))
def test_tone_output_is_a_valid_image(img, strength):
    out, _ = C.tone(img, strength=strength)
    assert_valid(out, img)


@given(images())
def test_tone_at_strength_zero_changes_nothing(img):
    out, _ = C.tone(img, strength=0.0)
    assert torch.allclose(out, img, atol=1e-4)


@given(images(), st.floats(0, 1))
def test_tone_keeps_the_order_of_lightness(img, strength):
    L_in = lab_of(img)[..., 0].flatten()
    L_out = lab_of(C.tone(img, strength=strength)[0])[..., 0].flatten()
    order = L_in.argsort()
    assert (L_out[order].diff() >= -2e-3).all()


@given(images(), st.floats(0.02, 0.3), st.floats(0, 1))
def test_saturation_keeps_lightness_and_hue(img, target, strength):
    out, info = C.saturation(img, target=target, strength=strength)
    assert_valid(out, img)
    a, b = lab_of(img), lab_of(out)
    assert same_lightness(a[..., 0], b[..., 0], tol=3e-3).all()
    c_in, c_out = C.chroma(a), C.chroma(b)
    sure = (c_in > 0.03) & (c_out > 0.03) & (b[..., 0] > HUE_VISIBLE)
    cross = a[..., 1] * b[..., 2] - a[..., 2] * b[..., 1]
    assert (cross.abs() / (c_in * c_out) < 0.05)[sure].all()


@given(gray_images())
def test_saturation_skips_monochrome(img):
    out, info = C.saturation(img)
    assert out is img and info["skipped"] == "near-monochrome"


@given(images(), st.floats(0, 1))
def test_faded_color_balance_output_is_a_valid_image(img, strength):
    out, info = C.color_balance(img, strength=strength, faded=True)
    assert_valid(out, img)
    assert info["levels"] is not None


@given(gray_images(), st.floats(0, 1))
def test_faded_color_balance_leaves_gray_alone(img, strength):
    out, _ = C.color_balance(img, strength=strength, faded=True)
    assert torch.allclose(out, img, atol=1e-4)


@given(images())
def test_faded_color_balance_at_strength_zero_changes_nothing(img):
    out, _ = C.color_balance(img, strength=0.0, faded=True)
    assert torch.allclose(out, img, atol=1e-4)


@given(st.floats(0.0, 0.12), st.floats(0.0, 0.12), st.floats(0.0, 0.12),
       st.floats(0.75, 1.0), st.floats(0.75, 1.0), st.floats(0.75, 1.0))
def test_channel_levels_undo_a_fade_that_differs_from_shadows_to_highlights(b_r, b_g, b_b, w_r, w_g, w_b):
    # a gray ramp seen through dyes that faded by different amounts: each channel has its own black and white point
    ramp = torch.linspace(0, 1, 4096).reshape(64, 64, 1).expand(64, 64, 3)
    lo, hi = torch.tensor([b_r, b_g, b_b]), torch.tensor([w_r, w_g, w_b])
    faded = lo + ramp * (hi - lo)
    out, info = C.channel_levels(faded, strength=1.0, max_gain=2.0)
    spread = out.max(-1).values - out.min(-1).values
    assert spread.max() < 0.01
    assert abs(out.mean() - faded.mean()) < 0.02              # the color comes back, not a contrast change


def test_zero_controls_on_flat_images():
    black = torch.zeros(32, 32, 3)
    assert torch.equal(C.saturation(black, mono_threshold=0)[0], black)
    scan = black + 0.5
    scan[0, 0] = 1
    assert torch.equal(C.channel_levels(scan, strength=0)[0], scan)
