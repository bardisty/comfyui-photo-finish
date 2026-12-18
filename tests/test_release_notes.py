import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("release_notes", ROOT / ".github" / "scripts" / "release_notes.py")
rn = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rn)

CHANGELOG = """# Changelog

Intro text.

## 0.7.0: Elements with alpha

Write Video writes elements with alpha.
Reload example 01 to use it.

### Before you update

- Reload example 01.

### New

- **Write Video** writes elements.

```text
## 9.9.9: a heading inside a fence is not a section
```

## 0.6.1

Fixes a crash. Nothing to do before updating.

### Before you update

- Nothing to do.

## 0.6.0: Older

Body without the heading.
"""

GENERATED = """## What's Changed
* fix: one thing by @someone in https://github.com/o/r/pull/1
* feat: another by @someone in https://github.com/o/r/pull/2


**Full Changelog**: https://github.com/o/r/compare/v0.6.1...v0.7.0"""


def test_finds_the_section_and_its_title():
    section = rn.find_section(CHANGELOG, "0.7.0")
    assert section.title == "Elements with alpha"
    assert section.body.startswith("Write Video writes elements with alpha.\nReload example 01 to use it.\n\n### Before")
    assert "### New" in section.body
    assert "0.6.1" not in section.body


def test_a_heading_inside_a_code_fence_neither_ends_nor_starts_a_section():
    section = rn.find_section(CHANGELOG, "0.7.0")
    assert "## 9.9.9: a heading inside a fence" in section.body
    assert section.body.endswith("```")
    assert rn.find_section(CHANGELOG, "9.9.9") is None


def test_a_heading_without_a_title():
    section = rn.find_section(CHANGELOG, "0.6.1")
    assert section.title == ""
    assert rn.release_title(section, "0.6.1") == "v0.6.1"
    assert rn.release_title(rn.find_section(CHANGELOG, "0.7.0"), "0.7.0") == "v0.7.0: Elements with alpha"


def test_crlf_and_a_v_prefix_read_the_same():
    crlf = CHANGELOG.replace("\n", "\r\n").replace("## 0.7.0", "## v0.7.0")
    assert rn.find_section(crlf, "0.7.0") == rn.find_section(CHANGELOG, "0.7.0")


def test_problems():
    assert rn.problems(rn.find_section(CHANGELOG, "0.7.0"), "0.7.0") == []
    assert rn.problems(rn.find_section(CHANGELOG, "0.6.1"), "0.6.1") == []
    assert "no section for 0.8.0" in rn.problems(rn.find_section(CHANGELOG, "0.8.0"), "0.8.0")[0]
    assert "no \"### Before you update\"" in rn.problems(rn.find_section(CHANGELOG, "0.6.0"), "0.6.0")[0]
    empty = rn.Section("", "A summary.\n\n### Before you update\n\n### New\n\n- Something.")
    assert "is empty" in rn.problems(empty, "1.0.0")[0]


def test_summary_is_the_text_before_the_first_subheading():
    assert rn.summary(rn.find_section(CHANGELOG, "0.7.0")) == "Write Video writes elements with alpha.\nReload example 01 to use it."
    assert rn.summary(rn.Section("", "### Before you update\n\n- Nothing to do.")) == ""


def test_summary_problems():
    def found(text):
        return rn.problems(rn.Section("", f"{text}\n\n### Before you update\n\n- Nothing to do."), "1.0.0")

    assert "has no summary" in found("")[0]
    assert "more than one paragraph" in found("One thing.\n\nAnother thing.")[0]
    for markdown in ["**QA Gate** holds it.", "Set `only` to all.", "See [the docs](https://x).", "- A list item.",
                     "Fixed.\n1. A numbered item.", "<b>Bold</b> text.", "> A quote."]:
        assert "has Markdown in it" in found(markdown)[0], markdown
    for plain in ["QA Gate holds it; set only to all.", "Costs 5 * 3 credits - or fewer.", "Uses 1.5 GB less memory."]:
        assert found(plain) == [], plain
    assert found("x" * rn.SUMMARY_LIMIT) == []
    assert "Keep it under" in found("x" * (rn.SUMMARY_LIMIT + 1))[0]
    # a summary problem and a missing heading are both reported
    both = rn.problems(rn.Section("", "**Bold**.\n\n### New\n\n- Something."), "1.0.0")
    assert len(both) == 2 and "Markdown" in both[0] and "no \"### Before you update\"" in both[1]


def test_registry_changelog_is_the_summary_on_one_line_then_a_link():
    assert rn.registry_changelog(rn.find_section(CHANGELOG, "0.7.0"), "0.7.0", "o/r") == (
        "Write Video writes elements with alpha. Reload example 01 to use it. "
        "Full notes: https://github.com/o/r/releases/tag/v0.7.0"
    )


def test_the_pull_request_list_is_folded_under_the_notes():
    notes = rn.release_notes(rn.find_section(CHANGELOG, "0.6.1"), GENERATED)
    assert notes == (
        "Fixes a crash. Nothing to do before updating.\n\n"
        "### Before you update\n\n- Nothing to do.\n\n"
        "<details>\n<summary>Pull requests in this release</summary>\n\n"
        "* fix: one thing by @someone in https://github.com/o/r/pull/1\n"
        "* feat: another by @someone in https://github.com/o/r/pull/2\n\n"
        "</details>\n\n"
        "**Full Changelog**: https://github.com/o/r/compare/v0.6.1...v0.7.0\n"
    )


def test_no_pull_requests_leaves_only_the_compare_link():
    assert rn.fold_generated("**Full Changelog**: https://x/compare/a...b") == "**Full Changelog**: https://x/compare/a...b"
    assert rn.fold_generated("") == ""


def test_main_check_and_notes(tmp_path, capsys):
    changelog = tmp_path / "CHANGELOG.md"
    changelog.write_text(CHANGELOG, encoding="utf-8")
    generated = tmp_path / "generated.md"
    generated.write_text(GENERATED, encoding="utf-8")
    out, title = tmp_path / "notes.md", tmp_path / "title.txt"

    assert rn.main(["check", "--version", "0.7.0", "--changelog", str(changelog)]) == 0
    assert rn.main(["check", "--version", "0.8.0", "--changelog", str(changelog)]) == 1
    assert "::error file=CHANGELOG.md::" in capsys.readouterr().out

    args = ["--generated", str(generated), "--out", str(out), "--title-out", str(title)]
    assert rn.main(["notes", "--version", "0.7.0", "--changelog", str(changelog), *args]) == 0
    assert title.read_text(encoding="utf-8") == "v0.7.0: Elements with alpha"
    assert out.read_text(encoding="utf-8").startswith("Write Video writes elements with alpha.")
    # no usable section: nothing is written and the release step fails
    assert rn.main(["notes", "--version", "0.6.0", "--changelog", str(changelog), *args[:2],
                    "--out", str(tmp_path / "x.md"), "--title-out", str(tmp_path / "x.txt")]) == 1
    assert not (tmp_path / "x.md").exists()

    registry = tmp_path / "registry.txt"
    assert rn.main(["registry", "--version", "0.6.1", "--changelog", str(changelog), "--repo", "o/r",
                    "--out", str(registry)]) == 0
    assert registry.read_text(encoding="utf-8") == (
        "Fixes a crash. Nothing to do before updating. Full notes: https://github.com/o/r/releases/tag/v0.6.1")


def test_the_version_reads_the_same_without_tomllib(monkeypatch, tmp_path):
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text('[build-system]\nrequires = ["x"]\n\n[project]\nname = "p"\nversion = "1.2.3"\n\n'
                         '[tool.x]\nversion = "9.9.9"\n', encoding="utf-8")
    expected = [rn.project_version(p) for p in (pyproject, ROOT / "pyproject.toml")]
    monkeypatch.setattr(rn, "tomllib", None)
    assert [rn.project_version(p) for p in (pyproject, ROOT / "pyproject.toml")] == expected
    assert expected[0] == "1.2.3"


def test_the_repo_changelog_has_notes_for_the_current_version():
    version = rn.project_version(ROOT / "pyproject.toml")
    section = rn.find_section((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), version)
    assert rn.problems(section, version) == []
