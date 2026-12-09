import os
import tempfile

import pytest
import torch
from hypothesis import given, strategies as st

from images import SEED
from photo_finish import delivery, scene


def photo(h, w, seed):
    """Fine noise: no row or column of it is ever one flat color."""
    return torch.rand(h, w, 3, generator=torch.Generator().manual_seed(seed))


@st.composite
def padded(draw):
    """A photo with a solid band on some of its sides, as Pad Image makes for outpainting."""
    h, w = draw(st.integers(20, 80)), draw(st.integers(20, 80))
    img = photo(h, w, draw(SEED))
    color = torch.tensor([draw(st.floats(0, 1)) for _ in range(3)])
    sides = {}
    for side in draw(st.sets(st.sampled_from(["top", "bottom", "left", "right"]), min_size=1)):
        sides[side] = draw(st.integers(1, 40))
    t, b, l, r = (sides.get(s, 0) for s in ("top", "bottom", "left", "right"))
    out = color.expand(h + t + b, w + l + r, 3).clone()
    out[t:t + h, l:l + w] = img
    return out, img, sides, color


@given(padded())
def test_padding_is_found_and_cropped_off(case):
    out, img, sides, color = case
    H, W = out.shape[:2]
    # what detect_padding promises to see: at least 2% of the side deep, and less than half of it
    big_enough = {s: d for s, d in sides.items() if d >= 0.02 * (H if s in ("top", "bottom") else W)
                  and d < (H if s in ("top", "bottom") else W) // 2}
    pad = scene.detect_padding(out)
    if not big_enough:
        assert pad is None or set(pad["sides"]) <= set(sides)
        return
    assert pad is not None and pad["sides"] == big_enough
    assert torch.allclose(torch.tensor(pad["color"]), color, atol=1e-6)
    if big_enough == sides:
        assert torch.equal(scene.crop_padding(out, pad), img)


@given(st.integers(8, 80), st.integers(8, 80), SEED)
def test_a_photo_without_padding_has_none(h, w, seed):
    assert scene.detect_padding(photo(h, w, seed)) is None


# Web Export's folder comes from the user's prefix; it must never land outside ComfyUI's output folder

PART = st.text(alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="\0"), max_size=12)


@given(st.lists(st.one_of(PART, st.sampled_from(["..", ".", "", "C:", "c:..", "\\\\server", "~"])), max_size=6),
       st.sampled_from(["/", "\\"]))
def test_web_export_stays_inside_the_output_folder(parts, sep):
    out = tempfile.gettempdir()
    try:
        folder, name = delivery.resolve(out, sep.join(parts))
    except ValueError:
        return                                    # refused is fine; escaping isn't
    assert os.path.commonpath([folder, os.path.abspath(out)]) == os.path.abspath(out)
    assert name and "/" not in name and "\\" not in name


@given(st.lists(st.text(alphabet="abcxyz_- 0123456789", min_size=1, max_size=8).filter(lambda p: p.strip(" .")),
                min_size=1, max_size=5))
def test_ordinary_prefixes_are_used_as_given(parts):
    out = tempfile.gettempdir()
    folder, name = delivery.resolve(out, "/".join(parts))
    assert name == parts[-1]
    assert os.path.normcase(folder) == os.path.normcase(os.path.abspath(os.path.join(out, *parts[:-1])))
