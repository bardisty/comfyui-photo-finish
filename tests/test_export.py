import os
from pathlib import Path

import pytest

from photo_finish import delivery


FILES = ["a_before.webp", "a_after.webp", "a_video.mp4", "a_poster.webp", "a.json"]


def snapshot(folder):
    return {f.name: f.read_bytes() for f in folder.iterdir() if f.is_file()}


@pytest.fixture
def export(tmp_path):
    folder = tmp_path / "web"
    stage = folder / "stage"
    stage.mkdir(parents=True)
    for name in FILES:
        (stage / name).write_bytes(f"new {name}".encode())
        if name != "a_poster.webp":  # a new addition should disappear if the manifest fails
            (folder / name).write_bytes(f"old {name}".encode())
    return folder, stage


@pytest.mark.parametrize("failure", FILES)
def test_failure_during_publish_restores_entire_previous_export(export, monkeypatch, failure):
    folder, stage = export
    before = snapshot(folder)
    replace = os.replace

    def fail(src, dst):
        if Path(src) == stage / failure:
            raise PermissionError("locked")
        replace(src, dst)

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(PermissionError, match="locked"):
        delivery.publish_export(stage, folder, FILES)
    assert snapshot(folder) == before
    assert not list(folder.glob(".photo-finish-*"))


def test_backup_is_retained_if_recovery_itself_fails(export, monkeypatch):
    folder, stage = export
    before = snapshot(folder)
    replace = os.replace

    def fail(src, dst):
        if Path(src) == stage / "a.json" or (Path(src).parent != stage and Path(dst).name == "a_after.webp"):
            raise PermissionError("locked")
        replace(src, dst)

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(OSError, match="rollback was incomplete") as exc:
        delivery.publish_export(stage, folder, FILES)
    backup, = folder.glob(".photo-finish-backup-*")
    assert str(backup) in str(exc.value)
    assert snapshot(backup)["a_after.webp"] == before["a_after.webp"]
    assert snapshot(folder)["a_before.webp"] == before["a_before.webp"]
    assert not (folder / "a_poster.webp").exists()


def test_copy_fallback_and_manifest_last(export, monkeypatch):
    folder, stage = export
    new = snapshot(stage)
    replace = os.replace
    installed = []

    def no_links(*args):
        raise OSError("hard links unavailable")

    def track(src, dst):
        replace(src, dst)
        installed.append(Path(dst).name)

    monkeypatch.setattr(os, "link", no_links)
    monkeypatch.setattr(os, "replace", track)
    assert delivery.publish_export(stage, folder, FILES) == sum(map(len, new.values()))
    assert installed == FILES
    assert snapshot(folder) == new
    assert not list(folder.glob(".photo-finish-*"))


def test_empty_staged_file_leaves_previous_export_intact(export):
    folder, stage = export
    before = snapshot(folder)
    (stage / "a_after.webp").write_bytes(b"")
    with pytest.raises(OSError, match="empty"):
        delivery.publish_export(stage, folder, FILES)
    assert snapshot(folder) == before
