"""Exercise the node entry points without starting a ComfyUI server."""
import asyncio
import importlib
import json
import math
import os
import sys
from types import SimpleNamespace as NS

import numpy as np
import pytest
import torch
from PIL import Image

import photo_finish
from photo_finish import faceid


@pytest.fixture
def pipeline(monkeypatch, tmp_path):
    # Only the host services used by execute and fingerprint_inputs.
    utils = NS(common_upscale=lambda x, w, h, *args: torch.nn.functional.interpolate(x, size=(h, w), mode="area"))
    comfy = NS(model_management=NS(), utils=utils)
    io = NS(ComfyNode=type("Node", (), {"hidden": NS(unique_id="1")}), Custom=str,
            NodeOutput=lambda *values, ui: NS(values=values, ui=ui))
    paths = NS(get_input_directory=lambda: str(tmp_path), get_output_directory=lambda: str(tmp_path),
               get_temp_directory=lambda: str(tmp_path), get_annotated_filepath=lambda name: str(tmp_path / name))
    vt = NS(VideoCodec=NS(H264="h264"), video_encoder_options=lambda *args: {},
            set_video_color_properties=lambda *args: None, BT709_NCL=1)
    for name, obj in {"comfy": comfy, "comfy.model_management": comfy.model_management, "comfy.utils": utils,
                      "comfy_api.latest": NS(io=io, ui=NS()), "comfy_api.latest._input_impl": NS(video_types=vt),
                      "comfy_execution.graph_utils": NS(ExecutionBlocker=lambda _: None), "folder_paths": paths}.items():
        monkeypatch.setitem(sys.modules, name, obj)
    try:
        yield importlib.import_module("photo_finish.pipeline")
    finally:
        for name in ("common", "pipeline", "streamvideo"):
            sys.modules.pop("photo_finish." + name, None)
            vars(photo_finish).pop(name, None)


def test_linked_loader_and_grayscale_replacement(pipeline, tmp_path, monkeypatch):
    name = "scan.png"
    gray = np.array([[10000, 50000]], dtype=np.uint16)
    Image.fromarray(gray).save(tmp_path / name)
    (tmp_path / "._scan.png").write_bytes(b"sidecar")
    assert torch.allclose(pipeline.QAGate._load(name)[0, 0, :, 0], torch.tensor([10000., 50000.]) / 65535)
    loader = pipeline.LoadPhotoFromFolder
    assert loader._files("")[1] == [name]

    # The folder's notes come before the photo's own. Either one, edited, runs the photo again.
    def notes():
        result = loader.execute("", 0)
        return result.values[2], next(line for line in result.ui["text"][0].splitlines() if "notes" in line)

    assert notes() == ("", "no notes (scan.txt, or _folder.txt for every photo)")
    seen = {loader.fingerprint_inputs("", 0)}
    shared, own = tmp_path / "_folder.txt", tmp_path / "scan.txt"
    for file, text, want, used in ((shared, "\ufeffSweden, around 1900\n", "Sweden, around 1900", "_folder.txt"),
                                   (own, "Two sisters", "Sweden, around 1900\nTwo sisters", "_folder.txt + scan.txt"),
                                   (shared, " \n", "Two sisters", "scan.txt")):
        file.write_text(text, encoding="utf-8")
        os.utime(file, (len(seen), len(seen)))
        assert notes() == (want, f"notes: {used}")
        assert loader.fingerprint_inputs("", 0) not in seen
        seen.add(loader.fingerprint_inputs("", 0))
    assert loader._notes_files(str(tmp_path), "_folder.jpg") == ["_folder.txt"]
    shared.unlink()
    own.unlink()
    graph = {"1": {"inputs": {"folder": ["2", 0], "index": ["3", 0]}},
             "2": {"class_type": "PrimitiveString", "inputs": {"value": ""}},
             "3": {"class_type": "PrimitiveInt", "inputs": {"value": 0}}}
    monkeypatch.setattr(pipeline, "_running_prompt", lambda: graph)
    expected = loader.fingerprint_inputs("", 0)
    assert loader.fingerprint_inputs(None, 0) == loader.fingerprint_inputs("", None) == expected
    graph["3"]["class_type"] = "DynamicIndex"
    assert math.isnan(loader.fingerprint_inputs(None, None))
    held = tmp_path / "photo_finish/scan/scan_2_review_00001_.png"
    held.parent.mkdir(parents=True)
    held.write_bytes(b"broken")
    result = loader.execute("", 0, only="held for review")
    assert "Could not read" in result.ui["text"][0] and result.values == (None,) * 9

    after = held.with_name("scan_2_after_00001_.png")
    Image.new("RGB", (8, 8)).save(after)
    os.utime(after, (100000, 100000))
    result = loader.execute("", 0, only="held for review")
    assert "Newer held take" in result.ui["text"][0]
    quoted = f'"{tmp_path}"'  # Windows' Copy as path
    assert loader._files(quoted)[:2] == (str(tmp_path), [name])
    result = loader.execute(quoted, 0, only="not finished")
    assert "already finished" in result.ui["text"][0]

    # Mark for retake in the review queue sends the photo through the batch again.
    batch_folder = str(tmp_path / "photo_finish")
    Image.new("RGB", (8, 8), "tan").save(held)
    skipped = {"total": 1, "next": None, "runs": [], "retakes": [], "seeds": {}, "queued": 0, "finished": 1, "held": 0, "problems": 0}
    assert loader.runs_needed(quoted, "not finished", "") == skipped
    choice = pipeline.review_queue.candidates(str(tmp_path), [name], batch_folder,
                                              lambda i: loader._saved(str(tmp_path / name), "scan", "", review_only=True))[0][0]
    choice.redo()
    assert loader.runs_needed(quoted, "not finished", "") == dict(skipped, runs=[0], retakes=[0], finished=0)
    result = loader.execute(quoted, 0, only="not finished")
    assert "marked for retake. Generating a new take." in result.ui["text"][0] and result.values[1] == "scan"

    assert loader.runs_needed(quoted, "every photo", "")["runs"] == [0]

    # The route behind the button: photos it already has in the queue stay out, and a refused folder says why.
    folder = {"folder": quoted, "only": "not finished", "output_folder": ""}
    loaded = {"class_type": "PhotoFinishLoadPhotoFromFolder", "inputs": {"index": 0}}
    prompts = []
    server = NS(prompt_queue=NS(get_current_queue_volatile=lambda: ([], [(0, "id", {"3": p}) for p in prompts])))
    monkeypatch.setitem(sys.modules, "server", NS(PromptServer=NS(instance=server)))
    monkeypatch.setitem(sys.modules, "aiohttp", NS(web=NS(json_response=lambda data, status=200: (status, data))))
    routes = importlib.import_module("photo_finish.routes")
    monkeypatch.delitem(sys.modules, "photo_finish.routes")

    def ask(**query):
        return asyncio.run(routes.runs_needed(NS(query={**folder, **query})))

    for other in ({}, {"_meta": {"title": "Load"}}, {"_meta": {"photo_finish_folder": dict(folder, only="every photo")}}):
        prompts.append({**loaded, **other})  # one crop, another folder's run, or the same folder with other settings
    assert ask() == (200, dict(skipped, runs=[0], retakes=[0], finished=0))
    prompts.append({**loaded, "_meta": {"photo_finish_folder": folder}})
    assert ask() == (200, dict(skipped, queued=1, finished=0))
    status, answer = ask(output_folder="../x")
    assert status == 400 and "output_folder" in answer["error"]
    status, answer = ask(folder="missing")
    assert status == 400 and "no folder at" in answer["error"]

    # QA Gate's buttons run a photo again after its take is saved, also when ComfyUI no longer has it cached.
    Image.new("RGB", (8, 8), "gray").save(held.with_name("scan_2_review_00002_.png"))
    marked = {"1": {"_meta": {"photo_finish_replay": True}, "inputs": {}}}
    for meta, run, loads in (({}, "resume-1", False), (marked, "resume-1", True), (marked, None, False)):
        monkeypatch.setattr(pipeline, "_running_prompt", lambda: meta)
        result = loader.execute(quoted, 0, only="not finished", batch_run=run)
        assert ("skipped" not in result.ui["text"][0], result.values[1]) == (loads, "scan" if loads else None)


def test_small_face_does_not_hide_added_or_missing_face(monkeypatch):
    scan = torch.zeros(300, 300, 3)
    result = scan.clone()
    small = {"box": (0, 0, 94, 94)}
    existing = {"box": (0, 0, 97, 97), "score": 1.0}
    missing = {"box": (150, 0, 260, 110)}
    added = {"box": (0, 150, 110, 260), "score": 1.0}
    monkeypatch.setattr(faceid, "detect", lambda x: [small, missing] if x is scan else [existing, added])
    faces, count = faceid.compare(scan, result, 96)
    assert count == 1
    assert [f["note"] for f in faces] == ["face not found in the result", "face in the result that isn't in the original"]
    assert faces[-1]["box"] == added["box"]


def test_rotated_pcm_clip_and_web_export(pipeline, tmp_path):
    av = pytest.importorskip("av")
    from photo_finish import streamvideo

    path = str(tmp_path / "portrait.mov")
    with av.open(path, "w") as out:
        v = out.add_stream("libx264", rate=24)
        codec = v.codec_context
        codec.width, codec.height, codec.pix_fmt = 96, 64, "yuv420p"
        if not hasattr(v, "set_display_rotation"):
            pytest.skip("PyAV cannot write display matrices")
        v.set_display_rotation(-90)
        a = out.add_stream("pcm_s16le", rate=48000, layout="stereo")
        pixels = np.zeros((64, 96, 3), np.uint8)
        pixels[:, :48, 0] = 255
        for _ in range(6):
            out.mux(v.encode(av.VideoFrame.from_ndarray(pixels, format="rgb24")))
        out.mux(v.encode(None))
        samples = np.tile(np.array([16384, -8192], np.int16), (1, 12000))
        f = av.AudioFrame.from_ndarray(samples, format="s16", layout="stereo")
        f.sample_rate = 48000
        out.mux(a.encode(f))
        out.mux(a.encode(None))
    clip = NS(get_stream_source=lambda: path)
    reader = streamvideo.Reader(clip)
    assert reader.info()[:2] == (64, 96)
    waveform = reader.audio()["waveform"]
    assert waveform[0, :, 0].tolist() == [0.5, -0.25]
    still = next(reader.frames(1))
    assert still[0, 8, 32, 0] > 0.9 and still[0, -8, 32, 0] < 0.1
    pipeline.WebExport.execute(still, still, "test", video=clip, image_format="jpeg", video_long_side=48)
    meta = json.loads((tmp_path / "test.json").read_text())["video"]
    assert (meta["width"], meta["height"]) == (32, 48)
    with Image.open(tmp_path / meta["poster"]) as poster:
        assert poster.size == (32, 48)
    output = NS(get_stream_source=lambda: str(tmp_path / meta["src"]))
    assert streamvideo.Reader(output).info()[:2] == (32, 48)
    assert 0.2 < streamvideo.Reader(output).audio()["waveform"].abs().mean() < 0.6


def test_video_approval_includes_interior_frames_and_sound(pipeline, tmp_path, monkeypatch):
    pytest.importorskip("av")
    from photo_finish import streamvideo

    sound = {"waveform": torch.zeros(1, 4, 12000), "sample_rate": 48000}
    images = torch.zeros(6, 32, 32, 3)

    class VideoInput:
        def get_stream_source(self):
            pytest.fail("The default host method transcodes the source")

    class Generated(VideoInput):
        def get_components(self):
            return NS(images=images, frame_rate=24, audio=sound)

    monkeypatch.setattr(streamvideo.vt, "VideoInput", VideoInput, raising=False)
    clip = Generated()

    def check(key):
        return pipeline.QAVideoGate.execute(key, clip).ui["qa"][0]

    key = check("")["key"]
    # A browser may still be reading the preview when the replay publishes it.
    preview = tmp_path / "photofinish_qa" / f"{key}.mp4"
    with preview.open("rb") as playing:
        assert check(key)["state"] == "approved"
        assert playing.read(4)
    images[1, 0, 0, 0] = 1 / 255
    assert check(key)["state"] == "waiting"
    images.zero_()
    images = images.to(torch.bfloat16)   # NumPy has no bfloat16
    assert check(key)["state"] == "approved"
    sound["waveform"][0, 0, 50] = 0.2
    assert check(key)["state"] == "waiting"

    def broken(*args, **kwargs):
        yield images[:2]
        raise ValueError("failed to decode")

    monkeypatch.setattr(streamvideo.Reader, "frames", broken)
    with pytest.raises(ValueError, match="failed to decode"):
        check(key)
    assert not list((tmp_path / "photofinish_qa").glob("_writing_*"))


@pytest.mark.parametrize("wave", [None, torch.empty(1, 2, 0)])
def test_empty_sound_is_silent(pipeline, wave, tmp_path):
    pytest.importorskip("av")
    from photo_finish import streamvideo

    audio = {"waveform": wave, "sample_rate": 48000}
    images = torch.zeros(2, 32, 32, 3)
    clip = NS(get_components=lambda: NS(images=images, frame_rate=24, audio=audio))
    assert streamvideo.Reader(clip).audio() is None
    assert "no sound" in pipeline.QAVideoGate.execute("", clip).ui["qa"][0]["report"][1]
    writer = streamvideo.Writer(str(tmp_path / "silent.mp4"), 32, 32, 24, audio=audio)
    writer.write(images)
    writer.close()
    assert writer.audio_stream is None


def test_multichannel_downmix_stays_in_range(pipeline, tmp_path):
    av = pytest.importorskip("av")
    from photo_finish import streamvideo

    path = str(tmp_path / "surround.wav")
    with av.open(path, "w") as out:
        stream = out.add_stream("pcm_s16le", rate=48000, layout="7.1")
        data = np.full((1, 8 * 1024), 16384, np.int16)
        f = av.AudioFrame.from_ndarray(data, format="s16", layout="7.1")
        f.sample_rate = 48000
        out.mux(stream.encode(f))
        out.mux(stream.encode(None))
    wave = streamvideo.Reader(NS(get_stream_source=lambda: path)).audio()["waveform"]
    assert wave.shape == (1, 2, 1024)
    assert 0.5 <= wave.abs().max() <= 1


@pytest.mark.parametrize("sr", [44000, 192000, 48000])
def test_unscaled_generated_clip_preserves_edges_and_sound(pipeline, tmp_path, sr):
    av = pytest.importorskip("av")
    images = torch.zeros(6, 35, 33, 3)
    images[:, -1, -1] = 1
    sound = {"waveform": torch.full((1, 4, sr // 4), 0.25), "sample_rate": sr}
    clip = NS(get_components=lambda: NS(images=images, frame_rate=24, audio=sound))
    gate = pipeline.QAVideoGate.execute("", clip).ui["qa"][0]
    preview = tmp_path / "photofinish_qa" / gate["video"]["filename"]
    pipeline.WebExport.execute(images[:1], images[:1], "test", video=clip, image_format="webp", video_long_side=0)
    manifest = json.loads((tmp_path / "test.json").read_text(encoding="utf-8"))
    assert (manifest["width"], manifest["height"]) == (33, 35)
    meta = manifest["video"]
    assert (meta["width"], meta["height"]) == (34, 36)
    with Image.open(tmp_path / meta["poster"]) as poster:
        assert poster.size == (34, 36)
        assert poster.getpixel((33, 35))[0] > 200
    for path in (preview, tmp_path / meta["src"]):
        with av.open(str(path)) as container:
            assert container.streams.audio[0].codec_context.sample_rate == 48000
            frames = list(container.decode(video=0))
            assert len(frames) == 6 and (frames[0].width, frames[0].height) == (34, 36)
        with av.open(str(path)) as container:
            samples = np.concatenate([frame.to_ndarray() for frame in container.decode(audio=0)], axis=1)
            assert 12000 <= samples.shape[1] < 13024 and samples.mean() > 0.15


def test_empty_clip_and_failed_encoder_setup(pipeline, monkeypatch):
    pytest.importorskip("av")
    from photo_finish import streamvideo

    clip = NS(get_components=lambda: NS(images=torch.empty(0, 32, 32, 3), frame_rate=24, audio=None))
    with pytest.raises(ValueError, match="no readable frames"):
        pipeline.QAVideoGate.execute("", clip)

    def fail(*args, **kwargs):
        raise ValueError("encoder unavailable")

    closed = []
    output = NS(add_stream=fail, close=lambda: closed.append(True))
    monkeypatch.setattr(streamvideo.av, "open", lambda *args, **kwargs: output)
    with pytest.raises(ValueError, match="encoder unavailable"):
        streamvideo.Writer("unused.mp4", 32, 32, 24)
    assert closed == [True]


@pytest.mark.parametrize("width,height,suffix", [(33, 35, "mkv"), (32, 32, "mkv"), (32, 32, "mp4")])
def test_file_export_counts_and_dimensions(pipeline, tmp_path, width, height, suffix):
    import shutil

    av = pytest.importorskip("av")
    from photo_finish import streamvideo

    path = tmp_path / f"input.{suffix}"
    with av.open(str(path), "w") as out:
        stream = out.add_stream("ffv1" if suffix == "mkv" else "libx264", rate=24)
        codec = stream.codec_context
        codec.width, codec.height = width, height
        codec.pix_fmt = "yuv444p" if suffix == "mkv" else "yuv420p"
        for _ in range(6):
            pixels = np.zeros((height, width, 3), np.uint8)
            out.mux(stream.encode(av.VideoFrame.from_ndarray(pixels, format="rgb24")))
        out.mux(stream.encode(None))

    saved = []

    def save_to(dest, **options):
        saved.append(options["codec"])
        shutil.copyfile(path, dest)

    clip = NS(get_stream_source=lambda: str(path), save_to=save_to)
    assert streamvideo.Reader(clip).info()[3] == (0 if suffix == "mkv" else 6)
    still = torch.zeros(1, height, width, 3)
    pipeline.WebExport.execute(still, still, "web", video=clip, video_long_side=0, image_format="jpeg")
    assert saved == (["h264"] if suffix == "mp4" else [])
    meta = json.loads((tmp_path / "web.json").read_text(encoding="utf-8"))["video"]
    size = (width + width % 2, height + height % 2)
    assert (meta["width"], meta["height"]) == size and meta["duration"] == 0.25
    with Image.open(tmp_path / meta["poster"]) as poster:
        assert poster.size == size
    with av.open(str(tmp_path / meta["src"])) as out:
        frames = list(out.decode(video=0))
        assert len(frames) == 6 and (frames[0].width, frames[0].height) == size


def test_audio_matches_host_last_decodable_track(pipeline, tmp_path):
    av = pytest.importorskip("av")
    from photo_finish import streamvideo

    path = str(tmp_path / "tracks.mkv")
    with av.open(path, "w") as out:
        tracks = [out.add_stream("pcm_s16le", rate=48000, layout="mono") for _ in range(2)]
        for stream, value in zip(tracks, (8192, -16384)):
            samples = np.full((1, 4096), value, np.int16)
            frame = av.AudioFrame.from_ndarray(samples, format="s16", layout="mono")
            frame.sample_rate = 48000
            out.mux(stream.encode(frame))
            out.mux(stream.encode(None))
    audio = streamvideo.Reader(NS(get_stream_source=lambda: path)).audio()
    assert torch.all(audio["waveform"] == -0.5)


def test_video_info_requires_frames_and_positive_rate(pipeline, tmp_path, monkeypatch):
    from contextlib import nullcontext

    av = pytest.importorskip("av")
    from photo_finish import streamvideo

    path = str(tmp_path / "audio.wav")
    with av.open(path, "w") as out:
        audio = out.add_stream("pcm_s16le", rate=48000, layout="mono")
        frame = av.AudioFrame.from_ndarray(np.zeros((1, 100), np.int16), format="s16", layout="mono")
        frame.sample_rate = 48000
        out.mux(audio.encode(frame))
    reader = streamvideo.Reader(NS(get_stream_source=lambda: path))
    with pytest.raises(ValueError, match="no readable frames"):
        reader.info()

    stream = NS(average_rate=None, guessed_rate=0, base_rate=24, frames=1)
    video = NS(streams=NS(video=[stream]), decode=lambda **kw: iter([NS(width=64, height=32)]))
    monkeypatch.setattr(reader, "_open", lambda: nullcontext(video))
    assert reader.info() == (64, 32, 24, 1)
    stream.base_rate = None
    with pytest.raises(ValueError, match="no usable frame rate"):
        reader.info()


def test_web_export_preserves_encoding_failure(pipeline, monkeypatch):
    pytest.importorskip("av")
    from photo_finish import streamvideo

    images = torch.zeros(1, 32, 32, 3)
    clip = NS(get_components=lambda: NS(images=images, frame_rate=24, audio=None))

    def fail_write(frames):
        raise ValueError("frame failed")

    def fail_close():
        raise OSError("cleanup failed")

    monkeypatch.setattr(streamvideo, "Writer", lambda *args, **kwargs: NS(write=fail_write, out=NS(close=fail_close)))
    with pytest.raises(ValueError, match="frame failed"):
        pipeline.WebExport.execute(images, images, "test", video=clip, image_format="jpeg")


def test_web_export_takes_the_bfloat16_clip_the_gate_approved(pipeline, monkeypatch, tmp_path):
    pytest.importorskip("av")
    images = torch.full((3, 32, 48, 3), 0.5, dtype=torch.bfloat16)
    clip = NS(get_components=lambda: NS(images=images, frame_rate=24, audio=None))
    key = pipeline.QAVideoGate.execute("", clip).ui["qa"][0]["key"]
    assert pipeline.QAVideoGate.execute(key, clip).ui["qa"][0]["state"] == "approved"
    pipeline.WebExport.execute(images[:1], images[:1], "bf16", video=clip, image_format="jpeg")
    names = {p.suffix for p in tmp_path.rglob("*bf16*")} | {p.suffix for p in tmp_path.rglob("bf16/*")}
    assert {".mp4", ".jpg"} <= names


def test_reuse_restoration_runs_the_model_only_when_the_result_would_differ(pipeline, tmp_path, monkeypatch):
    node = pipeline.ReuseRestoration

    def image_path(prefix, output, *size):
        folder, stem = os.path.split(os.path.join(output, prefix))
        os.makedirs(folder, exist_ok=True)
        return folder, stem, len(os.listdir(folder)) + 1, "", prefix

    monkeypatch.setattr(sys.modules["folder_paths"], "get_save_image_path", image_path, raising=False)
    monkeypatch.setitem(sys.modules, "comfy.cli_args", NS(args=NS(disable_metadata=False)))
    prompt = {"1": {"class_type": "LoadImage", "inputs": {"image": "a.png"}},
              "2": {"class_type": "KSampler", "inputs": {"image": ["1", 0], "seed": 5}},
              "3": {"class_type": "PhotoFinishReuseRestoration", "inputs": {"restored": ["2", 0], "original": ["1", 0]}}}
    monkeypatch.setattr(node, "hidden", NS(unique_id="3", prompt=prompt, extra_pnginfo={"workflow": {"nodes": []}}))
    photo, restored = torch.rand(1, 12, 16, 3), torch.rand(1, 12, 16, 3)
    prefix = "a/work/a_fibo"

    assert node.check_lazy_status(photo, prefix) == ["restored"]
    fresh = node.execute(photo, prefix, restored=restored)
    image, is_new, report = fresh.values
    assert is_new and report == "Saved a_fibo_00001_.png."
    assert (image - restored).abs().max() <= 0.5 / 255 + 1e-6
    with Image.open(tmp_path / prefix.replace("a_fibo", "a_fibo_00001_.png")) as saved:
        assert json.loads(saved.info["prompt"]) == prompt and "workflow" in saved.info

    assert node.check_lazy_status(photo, prefix) == []
    again = node.execute(photo, prefix)
    assert not again.values[1] and torch.equal(again.values[0], image) and "a_fibo_00001_.png" in again.values[2]

    assert node.check_lazy_status(photo, prefix, reuse=False) == ["restored"]
    assert node.check_lazy_status(photo.flip(1), prefix) == ["restored"]
    assert node.check_lazy_status(photo, "b/work/b_fibo") == ["restored"]
    prompt["2"]["inputs"]["seed"] = 6
    assert node.check_lazy_status(photo, prefix) == ["restored"]
    assert "No saved result" in node.execute(photo, prefix, restored=restored).values[2]
    prompt["2"]["inputs"]["seed"] = 5
    path = tmp_path / "a/work/a_fibo_00001_.png"
    path.write_bytes(path.read_bytes()[:-60])  # a save that was cut off
    assert node.check_lazy_status(photo, prefix) == ["restored"]
    with pytest.raises(ValueError, match="removed during this run"):
        node.execute(photo, prefix)
    with pytest.raises(ValueError, match="batch of 2"):
        node.execute(photo, prefix, restored=torch.cat([restored, restored]))


def test_find_corners_route_answers_for_auto_modes_and_real_files_only(pipeline, monkeypatch):
    scan = torch.full((1, 300, 400, 3), 0.95)
    scan[:, 60:240, 80:320] = 0.3
    asked = []

    def load_image(self, name):
        asked.append(name)
        if name != "scan.png":
            raise FileNotFoundError(r"C:\Users\someone\input" + name)
        return scan, None

    monkeypatch.setitem(sys.modules, "nodes", NS(LoadImage=type("LoadImage", (), {"load_image": load_image})))
    monkeypatch.setitem(sys.modules, "server", NS(PromptServer=NS()))
    monkeypatch.setitem(sys.modules, "aiohttp", NS(web=NS(json_response=lambda data, status=200: (status, data))))
    routes = importlib.import_module("photo_finish.routes")
    monkeypatch.delitem(sys.modules, "photo_finish.routes")

    def ask(**query):
        return asyncio.run(routes.find_corners(NS(query=query)))

    status, found = ask(image="scan.png", mode="auto: print")
    assert status == 200 and found["size"] == [400, 300] and json.dumps(found)
    for got, want in zip(found["corners"], ([0.2, 0.2], [0.8, 0.2], [0.8, 0.8], [0.2, 0.8])):
        assert got == pytest.approx(want, abs=0.01)
    status, answer = ask(image="gone.png", mode="auto: print")
    assert status == 400 and "someone" not in answer["error"]
    asked.clear()
    for query in ({"image": "scan.png", "mode": "manual"}, {"image": "scan.png"}, {"mode": "auto: print"}, {}):
        assert ask(**query)[0] == 400
    assert not asked
