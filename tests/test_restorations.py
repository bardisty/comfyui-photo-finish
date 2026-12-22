import copy

import pytest
from PIL import Image, PngImagePlugin

from photo_finish import restorations


def graph(seed=7, model="fibo.safetensors", crop="35"):
    """Example 07's shape: a batch loader, a crop, a prompt writer and a sampler behind Reuse Restoration (21)."""
    return {
        "3": {"class_type": "PhotoFinishLoadPhotoFromFolder", "inputs": {"folder": "scans", "index": 4, "batch_run": "resume-1"}},
        crop: {"class_type": "PhotoFinishPerspectiveCorrect", "inputs": {"image": ["3", 0], "corners": ""}},
        "8": {"class_type": "GetImageSize", "inputs": {"image": [crop, 0]}},
        "13": {"class_type": "PhotoFinishFiboEditPrompt", "inputs": {"image": [crop, 0], "known_facts": ["3", 2]}},
        "15": {"class_type": "UNETLoader", "inputs": {"unet_name": model}},
        "19": {"class_type": "KSampler", "inputs": {"model": ["15", 0], "positive": ["13", 0], "width": ["8", 0], "seed": seed}},
        "21": {"class_type": "PhotoFinishReuseRestoration",
               "inputs": {"restored": ["19", 0], "original": [crop, 0], "known_facts": ["3", 2], "filename_prefix": ["6", 4]}},
    }


def test_recipe_changes_with_whatever_makes_the_restoration():
    base = restorations.recipe(graph(), "21", "a family")
    assert base == restorations.recipe(copy.deepcopy(graph()), "21", "a family")
    assert base != restorations.recipe(graph(seed=8), "21", "a family")
    assert base != restorations.recipe(graph(model="other.safetensors"), "21", "a family")
    assert base != restorations.recipe(graph(), "21", "a wedding")
    rewired = graph()
    rewired["19"]["inputs"]["width"] = ["8", 1]
    assert base != restorations.recipe(rewired, "21", "a family")


def test_recipe_ignores_what_only_moves_through_the_batch():
    base = restorations.recipe(graph(), "21")
    other = graph(crop="99")  # other node numbers, the next photo and another folder to save in
    other["3"]["inputs"] = {"folder": "elsewhere", "index": 5}
    other["21"]["inputs"].update(filename_prefix="b/work/b_fibo", reuse=False)
    other["60"] = {"class_type": "PhotoFinishSmartSaturation", "inputs": {"image": ["21", 0], "strength": 2}}
    assert restorations.recipe(other, "21") == base


def test_recipe_refuses_to_guess():
    unconnected = graph()
    del unconnected["21"]["inputs"]["known_facts"]
    with pytest.raises(ValueError, match="its notes to known_facts"):
        restorations.recipe(unconnected, "21")
    whole_scan = graph()
    whole_scan["13"]["inputs"]["image"] = ["3", 0]  # the prompt writer sees the scan, not the crop that is compared
    with pytest.raises(ValueError, match="to original"):
        restorations.recipe(whole_scan, "21")
    for broken in (None, {}, {"21": {"class_type": "x", "inputs": {}}}, {"21": graph()["21"]}):
        with pytest.raises(ValueError):
            restorations.recipe(broken, "21")


def test_finds_saves_by_name_and_reads_only_their_own_record(tmp_path):
    made = restorations.record("photo", "recipe")
    info = PngImagePlugin.PngInfo()
    info.add_text(restorations.RECORD, '{"original": "photo", "recipe": "recipe"}')
    for name in ("a_fibo_00002_.png", "a_fibo_00010_.png", "a_fibo_00001_.png", "a_fibo_old_00003_.png", "ab_fibo_00011_.png"):
        Image.new("RGB", (8, 8)).save(tmp_path / name, pnginfo=info)
    assert restorations.saves(tmp_path, "a_fibo") == ["a_fibo_00010_.png", "a_fibo_00002_.png", "a_fibo_00001_.png"]
    assert restorations.saves(tmp_path / "missing", "a_fibo") == []
    assert restorations.made_with(tmp_path / "a_fibo_00002_.png") == made
    Image.new("RGB", (8, 8)).save(tmp_path / "plain.png")
    (tmp_path / "broken.png").write_bytes(b"not a picture")
    for text in ("[1]", "{", "null"):
        info = PngImagePlugin.PngInfo()
        info.add_text(restorations.RECORD, text)
        Image.new("RGB", (8, 8)).save(tmp_path / "odd.png", pnginfo=info)
        assert restorations.made_with(tmp_path / "odd.png") is None
    for name in ("plain.png", "broken.png", "missing.png"):
        assert restorations.made_with(tmp_path / name) is None
