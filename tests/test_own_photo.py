"""js/own_photo.js names a result after its photo, and has to arrive at the folder photo_slug gives the same name."""
import json
import os
import shutil
import subprocess

import pytest

from conftest import ROOT
from photo_finish import delivery

FILES = ["wallin_family_1907.jpg", "IMG_1234.JPG", "scans/Été à Lyon 1952.png", "a.b.c.tiff", "Oma & Opa (2).webp", "写真.jpg",
         "box\\Straße 5.png", "--x--.png", "x" * 80 + ".png"]


def test_editor_names_a_photo_like_the_server(tmp_path):
    runtime = shutil.which("node") or shutil.which("bun")
    if not runtime and not os.environ.get("CI"):
        pytest.skip("needs Node.js or Bun")
    assert runtime
    source = (ROOT / "js/own_photo.js").read_text(encoding="utf-8")
    start = source.index("function slug(")
    script = tmp_path / "slug.mjs"
    script.write_text(source[start:source.index("\n}\n", start) + 3]
                      + f"process.stdout.write(JSON.stringify({json.dumps(FILES)}.map(slug)));", encoding="utf-8")
    run = subprocess.run([runtime, str(script)], check=True, timeout=20, capture_output=True, text=True, encoding="utf-8")
    stems = [os.path.splitext(f.replace("\\", "/").rpartition("/")[2])[0] for f in FILES]
    assert json.loads(run.stdout) == [delivery.photo_slug(stem) for stem in stems]
