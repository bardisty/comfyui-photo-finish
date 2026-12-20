import json

import pytest

from photo_finish import delivery


def test_details_parse_to_qa_gates_record_or_nothing():
    assert delivery.parse_details(None) == delivery.parse_details("  ") == (None, None)
    for state in ("approved", "auto", "override", "held"):
        assert delivery.parse_details(json.dumps({"state": state, "lowest": 0.91})) == ({"state": state, "lowest": 0.91}, None)


@pytest.mark.parametrize("text", [
    "damage taken from the colorized image: 0.0% of the photo",   # Color Only's report, from a bypassed QA Gate's text
    '{"short_description": "A family portrait", "objects": []}',  # a JSON prompt, the same way
    '{"state": "waiting"}', "[1, 2]", '"auto"', "0.9", "null", "{not json"])
def test_anything_else_is_left_out_with_a_report_line(text):
    record, note = delivery.parse_details(text)
    assert record is None and note.startswith("details left out of the manifest: ")


def test_the_manifest_keeps_its_fields_and_adds_the_creation_time(tmp_path):
    path = tmp_path / "photo.json"
    data = {"schema": delivery.MANIFEST_SCHEMA, "id": "photo", "qa": {"state": "approved"}}
    written = delivery.write_manifest(str(path), data)
    assert json.loads(path.read_text(encoding="utf-8")) == written
    assert {k: v for k, v in written.items() if k != "created"} == data and "created" in written


def test_only_qa_gates_fields_are_kept():
    record = {"state": "approved", "lowest": 0.91, "held_because": []}
    text = json.dumps(dict(record, notes="private", path="/somewhere"))
    assert delivery.parse_details(text) == (record, None)


COLOR_ONLY = {"color": "colorized", "damaged": 0.072, "faces_taken_whole": 1, "repair": None, "protected": 0.013,
              "padding": False, "fit": "stretch", "match": 0.874}


def test_color_only_details_parse_to_its_record_or_nothing():
    assert delivery.parse_color_only(None) == delivery.parse_color_only("") == (None, None)
    # a future Color Only may add keys; only today's go into the manifest
    assert delivery.parse_color_only(json.dumps(dict(COLOR_ONLY, path="/somewhere"))) == (COLOR_ONLY, None)


def test_color_only_exports_locations_and_rejects_invalid_boxes():
    boxes = [[0.1, 0.2, 0.45, 0.95]]
    valid = dict(COLOR_ONLY, reconstructed_faces=boxes)
    assert delivery.parse_color_only(json.dumps(valid)) == (valid, None)
    assert delivery.parse_color_only(json.dumps(valid), {"state": "override"})[0] is None
    for bad in ([], boxes * 2, [1], [[0, 0, 1]], [[0, 0, 2, 1]], [[0, 0, 0, 1]],
                [[0, True, 1, 1]], [[0, 0, float("nan"), 1]], [["private", 0, 1, 1]]):
        assert delivery.parse_color_only(json.dumps(dict(COLOR_ONLY, reconstructed_faces=bad))) == (COLOR_ONLY, None)
    for bad in (False, -1, "0"):
        assert delivery.parse_color_only(json.dumps(dict(COLOR_ONLY, faces_taken_whole=bad)))[0] is None
    zero = dict(COLOR_ONLY, faces_taken_whole=0)
    for ok in (zero, dict(zero, reconstructed_faces=[])):
        assert delivery.parse_color_only(json.dumps(ok)) == (ok, None)
    for bad in (dict(zero, reconstructed_faces=boxes), dict(zero, fit="unknown"), dict(zero, repair="private"),
                dict(zero, match=float("inf"))):
        assert delivery.parse_color_only(json.dumps(bad))[0] is None


def test_only_the_matching_held_png_can_recover_its_record(tmp_path):
    import numpy as np
    import torch
    from PIL import Image, PngImagePlugin

    image = torch.linspace(0, 1, 180).reshape(1, 5, 12, 3)
    record = dict(COLOR_ONLY, reconstructed_faces=[[0.1, 0.2, 0.45, 0.95]])
    metadata = {}
    reasons = ["face 6 scored 0.33 (needs 0.80)", "Color Only reconstructed 1 face"]
    delivery.remember_held_details(metadata, image, record, reasons, original=1 - image)
    delivery.remember_held_details(metadata, 1 - image, dict(COLOR_ONLY, fit="cover crop"), original=image)
    info = PngImagePlugin.PngInfo()
    for key, value in metadata.items():
        info.add_text(key, json.dumps(value))
    path = tmp_path / "held.png"
    Image.fromarray((255 * image[0].numpy()).astype(np.uint8)).save(path, pnginfo=info)
    with Image.open(path) as im:
        assert json.loads(delivery.held_details(im)) == record
        assert delivery.held_review(im)[1:] == (reasons, delivery.saved_image_key(1 - image))
        im.putpixel((0, 0), (255, 255, 255))
        assert delivery.held_review(im) == ("", [], None)
        im.info["photo_finish_color_only"] = "[" * 2000 + "]" * 2000
        assert delivery.held_details(im) == ""
        im.info.clear()
        assert delivery.held_review(im) == ("", [], None)


def test_held_reason_without_color_only_and_malformed_png_records():
    import torch
    from PIL import Image

    im = Image.new("RGB", (8, 4))
    metadata = {}
    delivery.remember_held_details(metadata, torch.zeros((1, 4, 8, 3)), None, ["no face could be judged"])
    field = "photo_finish_held_because"
    records = metadata[field]
    im.info[field] = json.dumps(records)
    assert delivery.held_review(im) == ("", ["no face could be judged"], None)
    for bad in ("text", [None], [""], ["x" * 513], [{"field": 1}]):
        im.info[field] = json.dumps({next(iter(records)): bad})
        assert delivery.held_review(im) == ("", [], None)


def test_saved_crop_matches_both_images_not_counters_or_file_times(tmp_path):
    import numpy as np
    import torch
    from PIL import Image

    folder = tmp_path / "family"
    folder.mkdir()
    held = torch.zeros((1, 6, 8, 3))
    before = torch.linspace(-0.1, 1.1, 144).reshape(1, 6, 8, 3)
    metadata = {}
    delivery.remember_held_details(metadata, held, None, original=before)
    im = Image.new("RGB", (8, 6))
    im.info.update({k: json.dumps(v) for k, v in metadata.items()})
    _, _, expected = delivery.held_review(im)
    assert expected

    # Reproduce Save Image's clipping and truncation, not rounding.
    pixels = np.clip(255 * before[0].numpy(), 0, 255).astype(np.uint8)
    target = folder / "family_1_before_00003_.png"
    Image.fromarray(pixels).save(target)
    changed = pixels.copy()
    changed[0, 0, 0] += 1
    Image.fromarray(changed).save(folder / "family_1_before_00004_.png")
    Image.fromarray(pixels.reshape(8, 6, 3)).save(folder / "family_1_before_00005_.png")
    (folder / "family_1_before_00006_.png").write_bytes(b"interrupted")
    crop, name = delivery.matching_crop(folder, expected)
    assert name == target.name
    assert delivery.matching_crop(str(folder) + "/", expected)[1] == target.name
    torch.testing.assert_close(crop, torch.from_numpy(pixels).float()[None] / 255)

    # A changed held take invalidates its reference even if the original is still available.
    im.putpixel((0, 0), (1, 0, 0))
    assert delivery.held_review(im)[2] is None
    assert delivery.matching_crop(folder, None) == (None, None)
    target.unlink()
    for other in ("other_1_before_00003_.png", "family_1_before_backup.png", "family_2_review_00003_.png"):
        Image.fromarray(pixels).save(folder / other)
    assert delivery.matching_crop(folder, expected) == (None, None)


def test_missing_or_invalid_crop_info_preserves_older_review_details():
    import torch
    from PIL import Image

    im = Image.new("RGB", (4, 3))
    take = torch.zeros((1, 3, 4, 3))
    metadata = {}
    delivery.remember_held_details(metadata, take, COLOR_ONLY, ["held"])
    im.info.update({k: json.dumps(v) for k, v in metadata.items()})
    for invalid in (None, "../other.png", "x" * 64, [], {}, 12):
        im.info["photo_finish_before"] = json.dumps({delivery.saved_image_key(take): invalid})
        record, reasons, before = delivery.held_review(im)
        assert json.loads(record) == COLOR_ONLY and reasons == ["held"] and before is None


@pytest.mark.parametrize("text", [
    "damage taken from the colorized image: 7.2% of the photo",                   # Color Only's report
    json.dumps({k: v for k, v in COLOR_ONLY.items() if k != "match"}),
    "[1, 2]", "null", "{not json"])
def test_anything_else_on_color_only_is_left_out_with_a_report_line(text):
    record, note = delivery.parse_color_only(text)
    assert record is None and note.startswith("color_only left out of the manifest: ")


def test_color_only_is_left_out_when_qa_gate_passed_on_a_loaded_image():
    # examples 06, 07, 09 and 11: Color Only's record still arrives from the run, but the exported image is the loaded one
    text = json.dumps(COLOR_ONLY)
    record, note = delivery.parse_color_only(text, {"state": "override", "lowest": None})
    assert record is None and note.startswith("color_only left out of the manifest: ") and "Load image" in note
    for state in ("approved", "auto", "held"):
        assert delivery.parse_color_only(text, {"state": state}) == (COLOR_ONLY, None)
    assert delivery.parse_color_only(text, None) == (COLOR_ONLY, None)


def test_a_record_on_the_other_input_says_where_it_goes():
    record, note = delivery.parse_details(json.dumps(COLOR_ONLY))
    assert record is None and note.endswith("connect it to color_only")
    record, note = delivery.parse_color_only(json.dumps({"state": "approved", "lowest": 0.91}))
    assert record is None and note.endswith("connect it to details")


@pytest.mark.parametrize("marked_first", [True, False])
def test_identical_takes_do_not_borrow_another_gates_metadata(marked_first):
    import torch
    from PIL import Image

    image = torch.zeros((1, 4, 8, 3))
    marked = (COLOR_ONLY, ["reconstructed"], image)
    plain = (None, [], 1 - image)
    metadata = {}
    for record, reasons, before in ([marked, plain, marked] if marked_first else [plain, marked]):
        delivery.remember_held_details(metadata, image, record, reasons, before)
    png = Image.new("RGB", (8, 4))
    png.info.update({name: json.dumps(values) for name, values in metadata.items()})
    assert delivery.held_review(png) == ("", [], None)
