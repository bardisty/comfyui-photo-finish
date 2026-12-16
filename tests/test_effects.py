import torch
from hypothesis import given, strategies as st

from images import SEED, texture
from photo_finish import effects as E

SIZE = st.integers(1, 64)
FORMAT = st.sampled_from(list(E.FORMATS))
ISO = st.sampled_from(list(E.ISOS))


def valid(out, img):
    return out.shape == img.shape and bool(torch.isfinite(out).all()) and 0 <= out.min() and out.max() <= 1


@given(SIZE, SIZE, st.floats(0, 1), st.floats(0, 40))
def test_blur_keeps_a_flat_image_flat(h, w, v, sigma):
    out = E.gaussian_blur(torch.full((3, h, w), v), sigma)
    assert out.shape == (3, h, w) and torch.allclose(out, torch.full_like(out, v), atol=1e-5)


@given(SIZE, SIZE, SEED, FORMAT, ISO, st.floats(0, 3), st.floats(0, 1), st.integers(0, 2**63 - 1), st.booleans())
def test_grain_gives_a_valid_image_the_same_way_every_time(h, w, seed, fmt, iso, amount, color_amount, grain_seed,
                                                           existing):
    img = texture(h, w, seed)
    out, _ = E.grain(img, fmt, iso, amount, color_amount, grain_seed, existing)
    again, _ = E.grain(img, fmt, iso, amount, color_amount, grain_seed, existing)
    assert valid(out, img) and torch.equal(out, again)


# Torch's CPU generator keeps only the low 32 bits of a seed, so on CPU seeds 2**32 apart give the same grain (CUDA
# keeps the 48 bits that grain passes). Folding the high bits in would change the grain of saved workflows.
@given(st.integers(16, 64), st.integers(16, 64), SEED, st.integers(0, 2**32 - 1), st.integers(1, 2**32 - 1))
def test_a_new_seed_gives_new_grain(h, w, seed, a, step):
    img = texture(h, w, seed, lo=0.3, hi=0.7)
    one, _ = E.grain(img, seed=a, account_existing=False)
    two, _ = E.grain(img, seed=a + step, account_existing=False)
    assert not torch.equal(one, two)


@given(SIZE, SIZE, SEED, FORMAT, ISO)
def test_no_grain_at_amount_zero(h, w, seed, fmt, iso):
    img = texture(h, w, seed)
    out, _ = E.grain(img, fmt, iso, amount=0.0, color_amount=0.08)
    assert torch.allclose(out, img, atol=1e-4)


@given(SIZE, SIZE, SEED, st.floats(0, 1), st.floats(0.1, 5))
def test_halation_only_adds_light(h, w, seed, strength, radius):
    img = texture(h, w, seed)
    out, _ = E.halation(img, strength, radius)
    assert valid(out, img) and (out >= img - 1e-5).all()


@given(SIZE, SIZE, SEED)
def test_no_halation_at_strength_zero(h, w, seed):
    img = texture(h, w, seed)
    out, _ = E.halation(img, strength=0.0)
    assert torch.allclose(out, img, atol=1e-5)


@given(SIZE, SIZE, SEED, st.floats(0, 1))
def test_a_dim_photo_gets_no_glow(h, w, seed, strength):
    img = texture(h, w, seed, hi=0.6)          # linear light stays under the 0.45 floor
    out, info = E.halation(img, strength)
    assert info["coverage"] == 0 and torch.allclose(out, img, atol=1e-5)


def test_halation_follows_each_highlight():
    img = torch.zeros(100, 100, 3)
    img[48:52, 18:22] = torch.tensor([0., 1., 1.])
    img[48:52, 48:52] = torch.tensor([1., 0.9, 0.])
    img[48:52, 78:82] = 1.
    out, _ = E.halation(img)
    cyan, warm, white = out[52, [20, 50, 80]]
    assert cyan[0] == 0 and cyan[1] == cyan[2] > 0
    assert warm[0] > warm[1] > warm[2] == 0
    assert white[0] == white[1] == white[2] > 0

    film, _ = E.halation(img, tint=(1., 0.28, 0.06))
    red, green, blue = film[52, 20]
    assert red > green > blue > 0
