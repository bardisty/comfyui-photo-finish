"""Web Export's manifest: the schema version and the details (QA Gate's qa output) it keeps."""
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
