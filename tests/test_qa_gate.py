"""Exercise the real editor extension with a minimal DOM, without a browser or server."""
import os
import shutil
import subprocess

import pytest

from conftest import ROOT


def test_gate_replay_events(tmp_path):
    runtime = shutil.which("node") or shutil.which("bun")
    if not runtime and not os.environ.get("CI"):
        pytest.skip("needs Node.js or Bun")
    assert runtime
    source = (ROOT / "js/qa_gate.js").read_text(encoding="utf-8")
    harness = (ROOT / "tests/qa_gate.mjs").read_text(encoding="utf-8")
    script = tmp_path / "gate.mjs"
    script.write_text(harness.replace("// INSERT EXTENSION", "\n".join(
        line for line in source.splitlines() if not line.startswith("import "))), encoding="utf-8")
    subprocess.run([runtime, str(script)], check=True, timeout=20)
