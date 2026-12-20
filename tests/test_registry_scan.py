"""Keep text the Comfy Registry's malware scan flags out of the published package.

The registry runs YARA rules over every file `comfy node publish` uploads (git-tracked files minus .comfyignore),
comments and Markdown included, and flags the version on any match, whatever the code does. 0.5.0 was flagged for
the method-call spelling of Function.prototype.bind in js/qa_gate.js; 0.1.1-0.1.3 for reading environment variables
through os.environ.get. A flagged version stays flagged until a later version drops the text.

The rule source is private. These are the patterns seen matching in real flag reports (the registry shows them at
api.comfy.org/nodes/<pack>/versions?include_status_reason=true), as collected in
JasonHoku/ComfyUI-Ultimate-Auto-Sampler-Config-Grid-Testing-Suite tools/registry_scan.py. This file is under tests/,
which .comfyignore leaves out of the package, so it can spell them.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

PATTERNS = {
    "$http1": r"requests\.(get|post|put|delete|patch|head|request|Session)\(",
    "$http2": r"urllib\.request\.(urlopen|Request|urlretrieve)",
    "$http5": r"aiohttp\.ClientSession",
    "$socket3": r"\.connect\(",
    "$socket4": r"\.bind\(",
    "$socket_stage_recv": r"\.send\(",
    "$env_read1": r"os\.environ\[",
    "$env_read2": r"os\.environ\.get\(",
    "$env_read3": r"os\.getenv\(",
    "$proc_env1": r"subprocess\.(Popen|run|call|check_output)\(.*\benv=",
    "$subprocess_run_direct": r"subprocess\.run\(",
    "$subprocess_popen_direct": r"subprocess\.Popen\(",
    "$eval_direct": r"(?<![\w.])eval\((?!\))",
    "$exec_direct": r"(?<![\w.])exec\((?!\))",
    "$compile_exec_direct": r"compile\(.*?[\"'](exec|eval|single)[\"']",
    "$import_func_direct": r"__import__\(",
    "$getframe": r"sys\._getframe\(",
    "$import1": r"cryptography",
    "$pathlib3": r"Path\([^)]*\)\.read_bytes\(\)",
    "$blacklisted_url": r"://drive\.google\.com",
    "$media_subprocess_list_direct": r"\[\s*[\"'](ffmpeg|ffprobe|yt-dlp|youtube-dl|curl|wget|aria2c)[\"']",
}
FLAGGED = {ident: re.compile(pattern, re.IGNORECASE) for ident, pattern in PATTERNS.items()}
BINARY = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".mp4", ".webm", ".woff", ".woff2", ".ttf", ".zip"}


def comfyignore() -> list[str]:
    lines = (ROOT / ".comfyignore").read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")]


def ignored(path: str, patterns: list[str]) -> bool:
    for pattern in patterns:
        if pattern.endswith("/"):
            if path.startswith(pattern) or f"/{pattern}" in f"/{path}":
                return True
        elif path == pattern or path.endswith(f"/{pattern}"):
            return True
    return False


def test_comfyignore_uses_only_patterns_this_test_understands():
    # comfy-cli reads .comfyignore as gitignore patterns; ignored() handles folders ("docs/images/") and names only
    assert all(re.fullmatch(r"[\w.\-/]+", pattern) for pattern in comfyignore())


@pytest.mark.parametrize("line", ["reviewRequests.get(from)", "reviewRequests.delete(from)"])
def test_http_rule_matches_inside_mixed_case_identifiers(line):
    # The registry flagged both JavaScript Map calls in 0.7.0 as Python HTTP calls.
    assert FLAGGED["$http1"].search(line)


@pytest.mark.skipif(not shutil.which("git") or not (ROOT / ".git").exists(), reason="needs a git checkout")
def test_the_published_files_have_nothing_the_registry_scan_flags():
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
    patterns = comfyignore()
    shipped = [f for f in files if f and not ignored(f, patterns)]
    assert "js/qa_gate.js" in shipped and not any(f.startswith("tests/") for f in shipped)

    found = []
    for name in shipped:
        if Path(name).suffix.lower() in BINARY:
            continue
        text = (ROOT / name).read_text(encoding="utf-8", errors="replace")
        for n, line in enumerate(text.splitlines(), 1):
            for ident, regex in FLAGGED.items():
                if regex.search(line):
                    found.append(f"{name}:{n} {ident}: {line.strip()[:100]}")
    assert not found, "the Comfy Registry's scan would flag the release for:\n" + "\n".join(found)
