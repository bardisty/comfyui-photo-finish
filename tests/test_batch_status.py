import json
import os

from PIL import Image
from PIL.PngImagePlugin import PngInfo

from photo_finish import batch


def save(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (16, 12), "gray").save(path)
    return path


def export(directory):
    name = directory.name
    web = directory / "web"
    before = save(web / f"{name}_before.webp")
    after = save(web / f"{name}_after.webp")
    manifest = web / f"{name}.json"
    manifest.write_text(json.dumps(dict(id=name, before=before.name, after=after.name, video=None)))
    return manifest


def test_status_counts_once_and_reads_without_changing_the_queue(tmp_path):
    root = tmp_path / "results"
    names = [f"{n}.png" for n in "abcdefgh"]
    for name in names:
        save(tmp_path / name)
    save(root / "a/a_2_after_00001_.png")
    save(root / "a/a_2_review_00001_.png")
    export(root / "a")
    save(root / "b/b_2_review_00001_.png")
    save(root / "c/c_2_review_00001_.png")
    save(root / "c/c_2_review_00002_.png").write_bytes(b"bad")
    save(root / "d/d_2_after_00001_.png").write_bytes(b"")
    save(root / "e/e_2_after_00001_.png")
    batch.reserve_source(root / "f", "f", batch.read_scan(tmp_path / "f.png"))
    save(root / "f/f_2_after_00001_.png")
    Image.new("RGB", (16, 12), "red").save(tmp_path / "f.png")
    (tmp_path / "g.png").write_bytes(b"bad scan")
    (root / ".photo-finish-review-test.json").write_text("[]")

    def status():
        def saved_at(index, damaged):
            name = names[index]
            pid = name[0]
            return pid, root / pid, batch.inspect_photo(root / pid, pid, tmp_path / name, damaged)
        return batch.status_report(names, saved_at)

    def snapshot():
        return {p: p.read_bytes() if p.is_file() else None for p in tmp_path.rglob("*")}

    before = snapshot()
    report = status()
    assert snapshot() == before
    assert "8 photos, 2 finished, 1 awaiting review" in report
    assert "1 unprocessed, 3 damaged, 1 mismatched" in report
    assert "1 finished with missing or incomplete web exports" in report
    assert "[2] c.png — damaged — unreadable c_2_review_00002_.png" in report
    assert "e.png — finished — missing web files, unverified source" in report
    assert "f.png — mismatched — source mismatch" in report
    assert "g.png — damaged" in report
    assert "h.png — unprocessed" in report
    # Photos that need something done come first. Each keeps the loader's index.
    rows = [line[1] for line in report.split("\n\n", 1)[1].split("\n") if line]
    assert rows == list("12356047"), report
    export(root / "e")
    assert "0 finished with missing or incomplete web exports" in status()


def test_report_accepts_empty_folder():
    assert batch.status_report([], None).startswith("0 photos")


def test_report_explains_an_unused_output_folder(tmp_path):
    source = save(tmp_path / "one.png")
    directory = tmp_path / "out" / "one"

    def saved_at(index, damaged):
        return "one", directory, batch.inspect_photo(directory, "one", source, damaged)

    report = batch.status_report(["one.png"], saved_at)
    assert report.startswith("1 photo,") and "No results found" in report
    assert not directory.parent.exists()


def test_web_status_checks_local_files_and_rejects_arbitrary_paths(tmp_path):
    directory = tmp_path / "a"
    manifest = export(directory)
    assert not batch.web_problem(directory)
    original = json.loads(manifest.read_text())
    manifest.write_text("{")
    assert batch.web_problem(directory)
    save(directory / "other.webp")
    manifest.write_text(json.dumps(dict(original, after="../other.webp")))
    assert batch.web_problem(directory)
    manifest.write_text(json.dumps(dict(original, video={"src": "a_video.mp4", "poster": "a_poster.webp"})))
    assert batch.web_problem(directory)
    (manifest.parent / "a_video.mp4").write_bytes(b"video")
    save(manifest.parent / "a_poster.webp")
    assert not batch.web_problem(directory)
    (manifest.parent / "a_after.webp").write_bytes(b"damaged")
    assert batch.web_problem(directory) == "missing or unreadable web after"


def test_queue_folder_runs_only_the_photos_that_need_it(tmp_path):
    names = [f"{n}.png" for n in "abcdef"]
    for name in names:
        save(tmp_path / name)
    root = tmp_path / "out"
    save(root / "a/a_2_after_00001_.png")
    for pid in "bc":
        save(root / f"{pid}/{pid}_2_review_00001_.png")
    save(root / "d/d_2_review_00001_.png").write_bytes(b"bad")
    batch.reserve_source(root / "e", "e", batch.read_scan(tmp_path / "e.png"))
    Image.new("RGB", (16, 12), "red").save(tmp_path / "e.png")

    def saved_at(index, damaged=None):
        pid = names[index][0]
        saved = batch.inspect_photo(root / pid, pid, tmp_path / names[index], damaged)
        return pid, root / pid, dict(saved, retake=pid == "c")

    whole = batch.runs_needed(names, saved_at)
    assert whole == dict(total=6, next=None, runs=[2, 3, 5], retakes=[2], seeds={}, queued=0, finished=1, held=1, problems=1)
    # Checked in parts, each one from where the last stopped, it finds the same photos.
    parts, start = [], 0
    while start is not None:
        parts.append(batch.runs_needed(names, saved_at, start, seconds=0))
        start = parts[-1]["next"]
    assert [p["next"] for p in parts] == [1, 2, 3, 4, 5, None]
    for key in ("runs", "retakes"):
        assert sum((p[key] for p in parts), []) == whole[key]
    for key in ("finished", "held", "problems"):
        assert sum(p[key] for p in parts) == whole[key]
    assert batch.runs_needed(names, saved_at, 6)["next"] is None

    # every photo: no need to check what's finished, but a retake's seed still goes with its photo
    def seeds_at(index):
        if index == 1:
            raise OSError("unreadable scan")  # its own run will say so
        return {"19.seed": [7, 8]} if index == 4 else {}

    every = batch.runs_needed(names, None, seeds_at=seeds_at)
    assert (every["runs"], every["seeds"], every["problems"]) == (list(range(6)), {4: {"19.seed": [7, 8]}}, 0)

    report = batch.status_report(names, saved_at)
    assert "6 photos, 1 finished, 1 awaiting review\n1 marked for retake. Press Queue folder" in report
    assert "[2] c.png — marked for retake" in report


def test_a_photo_keeps_the_seed_its_result_was_made_with(tmp_path):
    folder = tmp_path / "a"
    folder.mkdir()

    def put(name, when, seeds=None, only="not finished", prompt=None):
        info = PngInfo()
        node = {"class_type": "PhotoFinishLoadPhotoFromFolder", "inputs": {"only": only}}
        if seeds is not None:
            node["_meta"] = {"photo_finish_seeds": seeds}
        info.add_text("prompt", json.dumps({"3": node}) if prompt is None else prompt)
        Image.new("RGB", (8, 8)).save(folder / name, pnginfo=info)
        os.utime(folder / name, (when, when))

    first, second = {"19.seed": [7, 100]}, {"19.noise_seed": [7, 200]}
    assert batch.own_seeds(folder) == {}
    put("a_2_review_00001_.png", 1000)
    assert batch.own_seeds(folder) == {}
    put("a_2_review_00002_.png", 2000, first)
    assert batch.own_seeds(folder) == first
    # Approved in Example 10, whose prompt says nothing about the sampler. A later take that lost to it doesn't count.
    put("a_2_after_00001_.png", 3000, only="review queue")
    put("a_2_review_00003_.png", 4000, second)
    assert batch.own_seeds(folder) == first
    put("a_2_after_00002_.png", 5000, second)  # approved in Example 07
    assert batch.own_seeds(folder) == second
    put("a_2_after_00003_.png", 6000)  # the whole folder with the batch's seed
    assert batch.own_seeds(folder) == {}
    for odd in ({"3.folder": [7, 8]}, {"19.seed": [7, "8"]}, {"19.seed": [7]}, {"19.seed": 7}, {"19.seed": [True, 8]}, [1], "x"):
        put("a_2_after_00004_.png", 7000, odd)
        assert batch.own_seeds(folder) == {}
    for text in ("{", "[]", "null", '{"3": 1}'):
        put("a_2_after_00004_.png", 7000, prompt=text)
        assert batch.own_seeds(folder) in ({}, first, second)
