"""Image strategies shared by the tests."""
import torch
import torch.nn.functional as F
from hypothesis import strategies as st

from photo_finish import color as C


def texture(h, w, seed, lo=0.0, hi=1.0, gray=False, grain=0.03):
    """A photo-like image [h, w, 3]: smooth shapes plus a little fine noise, so there are edges to align on."""
    g = torch.Generator().manual_seed(seed)
    c = 1 if gray else 3
    base = torch.rand(1, c, max(2, h // 6), max(2, w // 6), generator=g)
    img = F.interpolate(base, size=(h, w), mode="bicubic", align_corners=False)[0].permute(1, 2, 0)
    img = img + grain * (torch.rand(h, w, c, generator=g) - 0.5)
    return (lo + (hi - lo) * img.clamp(0, 1)).expand(h, w, 3).contiguous()


def tint(img, a, b):
    """img with (a, b) added to its OKLab color: same lightness, a uniform color cast."""
    lab = C.srgb_to_oklab(img)
    lab = torch.cat([lab[..., :1], lab[..., 1:] + torch.tensor([a, b], dtype=img.dtype)], -1)
    return C.oklab_to_srgb(lab)


SEED = st.integers(0, 2**32 - 1)
TINT = st.tuples(st.floats(-0.03, 0.03), st.floats(-0.03, 0.03))


# Gamut mapping accepts channels up to 1e-4 outside 0..1 in linear light, then clamps. Near black that moves
# OKLab hue a lot but the pixel by under half an 8-bit level, so hue is only checked where it can be seen.
HUE_VISIBLE = 0.2


def same_lightness(L1, L2, tol=2e-3):
    """OKLab L within tol, or no visible difference: near black, where L is very sensitive, under half an
    8-bit level between grays of the two lightnesses."""
    gray = lambda L: C.linear_to_srgb(L.clamp(0, 1) ** 3)
    return ((L1 - L2).abs() < tol) | ((gray(L1) - gray(L2)).abs() < 0.5 / 255)
