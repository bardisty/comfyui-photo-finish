"""Web Export's manifest: the schema version and the details (QA Gate's qa output) it keeps."""
import json

import pytest

from photo_finish import delivery


def test_details_parse_to_an_object_or_nothing():
    assert delivery.parse_details(None) is None and delivery.parse_details("  ") is None
    assert delivery.parse_details('{"state": "auto", "lowest": 0.91}') == {"state": "auto", "lowest": 0.91}


@pytest.mark.parametrize("text", ["face 1: 0.91 same person", "[1, 2]", '"auto"', "0.9", "null", "{not json"])
def test_details_that_are_not_a_json_object_are_refused(text):
    with pytest.raises(ValueError, match="^Web Export: details takes QA Gate's qa output"):
        delivery.parse_details(text)


def test_the_manifest_keeps_its_fields_and_adds_the_creation_time(tmp_path):
    path = tmp_path / "photo.json"
    data = {"schema": delivery.MANIFEST_SCHEMA, "id": "photo", "qa": {"state": "approved"}}
    written = delivery.write_manifest(str(path), data)
    assert json.loads(path.read_text(encoding="utf-8")) == written
    assert {k: v for k, v in written.items() if k != "created"} == data and "created" in written
