"""Exercise Example 10 in the real editor, without running a sampler or downloading models."""
import hashlib
import io
import json
import uuid
from functools import partial

from PIL import Image, ImageColor, PngImagePlugin


def png(color, before=None):
    im = Image.new("RGB", (240, 180), color)
    info = PngImagePlugin.PngInfo()
    if before:
        # Simulate a tiny, unscored reconstruction. Include the original batch decision.
        key = hashlib.sha256(b"(180, 240, 3)" + im.tobytes()).hexdigest()
        record = dict(color="colorized", damaged=0.1, faces_taken_whole=1, repair=None, protected=None,
                      padding=False, fit="stretch", match=0.9, reconstructed_faces=[[0.3, 0.2, 0.5, 0.5]])
        info.add_text("photo_finish_color_only", json.dumps({key: record}))
        info.add_text("photo_finish_held_because", json.dumps({key: ["Color Only reconstructed 1 face"]}))
        crop = Image.new("RGB", im.size, before)
        info.add_text("photo_finish_before", json.dumps({key: hashlib.sha256(b"(180, 240, 3)" + crop.tobytes()).hexdigest()}))
    buf = io.BytesIO()
    im.save(buf, format="PNG", pnginfo=info)
    return buf.getvalue()


def upload_png(run, page, subfolder, name, data, kind):
    response = page.request.post(run.url + "/upload/image", multipart={
        "type": kind, "subfolder": subfolder,
        "image": {"name": name, "mimeType": "image/png", "buffer": data}})
    assert response.ok and response.json()["name"] == name


def remove_queued_prompt(page, action, expected):
    # Simulate a queue removal. The server never executes this prompt or records history.
    removed = str(uuid.uuid4())
    page.route("**/api/prompt", lambda route: route.fulfill(json={"prompt_id": removed, "number": 1,
                                                                "node_errors": {}}), times=1)
    with page.expect_response("**/api/prompt"):
        page.get_by_role("button", name=action, exact=True).first.click()
    page.evaluate("""async () => {
        const { api } = await import("/scripts/api.js");
        api.dispatchEvent(new CustomEvent("status", {detail: {exec_info: {queue_remaining: 0}}}));
    }""")
    page.get_by_text(expected, exact=True).first.wait_for(timeout=15_000)
    assert page.get_by_role("button", name="Approve & continue", exact=True).first.is_enabled()


def check_review(run, page, mode):
    batch = "photo_finish_test_" + uuid.uuid4().hex
    upload = partial(upload_png, run, page)

    # Identical images are deliberate. The approval of one must never apply to another.
    scan, held = png("gray"), png("tan", before="white")
    for name in ("a", "b", "c", "d", "e"):
        upload(batch, name + ".png", scan, "input")
        if name in ("b", "d"):
            upload(f"{batch}/{name}", name + "_2_review_00001_.png", held, "output")
    upload(batch + "/a", "a_2_after_00001_.png", scan, "output")
    # b has only a mismatch. For d, the matching file is neither the newest nor the same counter.
    upload(batch + "/b", "b_1_before_00001_.png", png("black"), "output")
    upload(batch + "/d", "d_1_before_00003_.png", png("white"), "output")
    upload(batch + "/d", "d_1_before_00004_.png", png("black"), "output")

    # Make e through the real QA Gate and Save Image so the test also covers the metadata writer.
    upload(batch + "_source", "before.png", png("black"), "input")
    upload(batch + "_source", "take.png", png("tan"), "input")
    prompt = {
        "1": {"class_type": "LoadImage", "inputs": {"image": f"{batch}_source/before.png"}},
        "2": {"class_type": "LoadImage", "inputs": {"image": f"{batch}_source/take.png"}},
        "3": {"class_type": "PhotoFinishQAGate", "inputs": {"image": ["2", 0], "original": ["1", 0],
              "approval": "", "auto_approve_faces": 0.8, "min_face": 96}},
        "4": {"class_type": "SaveImage", "inputs": {"images": ["1", 0], "filename_prefix": f"{batch}/e/e_1_before"}},
        "5": {"class_type": "SaveImage", "inputs": {"images": ["3", 2], "filename_prefix": f"{batch}/e/e_2_review"}},
    }
    page.evaluate("async p => await window.app.loadApiJson(p, 'save-held-take')", prompt)
    assert run.queue_current(page, mode, "save held take", 120)
    # Change just the save prefix. The new prompt must carry the held details
    # even though ComfyUI can reuse the inputs to QA Gate.
    prompt["5"]["inputs"]["filename_prefix"] = f"{batch}/retry/e_2_review"
    page.evaluate("async p => await window.app.loadApiJson(p, 'retry-save')", prompt)
    entry = run.queue_current(page, mode, "retry held save", 120)
    assert entry
    saved = entry["outputs"]["5"]["images"][0]
    response = page.request.get(run.url + "/view", params=saved)
    assert response.ok
    with Image.open(io.BytesIO(response.body())) as retried:
        for field in ("photo_finish_before", "photo_finish_held_because"):
            assert any(json.loads(retried.info[field]).values()), field
    workflow = json.loads(next(run.examples_dir.glob("10_*.json")).read_text(encoding="utf-8"))
    for node in workflow["nodes"]:
        if node["type"] in ("PhotoFinishLoadPhotoFromFolder", "PrimitiveString"):
            key = "folder" if node["type"] == "PhotoFinishLoadPhotoFromFolder" else "value"
            node["widgets_values"][0] = node["widgets_values_named"][key] = batch

    previous_prompt = None

    def open_queue():
        nonlocal previous_prompt
        page.evaluate("""async data => {
          const a = window.app;
          await a.loadGraphData(data, true, true, "review-queue");
          const gate = a.graph.nodes.find(n => n.type === "PhotoFinishQAGate");
          const c = a.canvas;
          c.ds.scale = 0.9;
          c.ds.offset = [450 - gate.pos[0], 90 - gate.pos[1]];
          c.setDirty(true, true);
        }""", workflow)
        page.keyboard.press("Escape")
        entry = run.queue_current(page, mode, "review queue", 120)
        assert entry
        previous_prompt = entry["prompt"][1]
        return entry["outputs"]

    def check_original(outputs, color, fallback):
        assert ("7" in outputs) == fallback, "Perspective Correct should run only for an unverified crop"
        ref = outputs["4"]["qa"][0]["original"]
        response = page.request.get(run.url + "/view", params=ref)
        assert response.ok and Image.open(io.BytesIO(response.body())).getpixel((0, 0))[:3] == ImageColor.getrgb(color)

    def wait(text):
        page.get_by_text(text, exact=True).first.wait_for(timeout=60_000)

    def button(text):
        return page.get_by_role("button", name=text, exact=True).first

    check_original(open_queue(), "gray", fallback=True)
    wait("Reviewing 1 of 3 — b.png")
    crop_warning = "No verified crop. Check the alignment before approving."
    wait(crop_warning)
    source_warning = "No source fingerprint. Check that the input and output folders belong to the same batch."
    assert page.get_by_text(source_warning, exact=True).first.evaluate("e => e.style.color") == "rgb(240, 200, 40)"
    assert page.get_by_text(crop_warning, exact=True).first.evaluate("e => e.style.color") == "rgb(240, 200, 40)"
    wait("Held because Color Only reconstructed 1 face.")
    marker = button("1: unscored Reconstructed")
    marker.click()
    assert marker.get_attribute("aria-pressed") == "true"
    slider = page.get_by_role("slider", name="Before and after split").first
    slider.press("ArrowRight")
    assert slider.get_attribute("aria-valuenow") == "55"
    button("Full photo").click()
    assert marker.get_attribute("aria-pressed") == "false"
    # Start the drag on the reconstructed face. A drag moves the split, a click zooms.
    x, y, width = slider.evaluate("""c => {
        const r = c.getBoundingClientRect(), s = Math.min(r.width / c.width, r.height / c.height);
        return [r.x + r.width / 2 - c.width * s * 0.1, r.y + r.height / 2 - c.height * s * 0.15, c.width * s];
    }""")
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + width * 0.3, y, steps=6)
    page.mouse.up()
    assert 68 <= int(slider.get_attribute("aria-valuenow")) <= 72 and marker.get_attribute("aria-pressed") == "false"
    page.mouse.click(x, y)
    assert marker.get_attribute("aria-pressed") == "true"
    # Hold a real upload until another tab is active. Returning to this tab
    # must explain that the file was not submitted as a replacement.
    uploads = []
    gate_panel = page.evaluate_handle("""() => window.app.graph.getNodeById(4).widgets
        .find(w => w.name === 'approval').element""")
    page.route("**/api/upload/image", lambda route: uploads.append(route), times=1)
    with page.expect_file_chooser() as picker:
        button("Load image…").click()
    with page.expect_request("**/api/upload/image"):
        picker.value.set_files({"name": batch + "_unused.png", "mimeType": "image/png", "buffer": png("blue")})
    page.get_by_role("tab", name="retry-save").last.click()
    page.wait_for_function("() => window.app.graph.getNodeById(4)?.type === 'SaveImage'")
    with page.expect_response("**/api/upload/image"):
        uploads[0].continue_()
    page.wait_for_function("panel => panel.textContent.includes('Nothing was queued')", arg=gate_panel)
    page.get_by_role("tab", name="review-queue").last.click()
    wait("Another workflow was open when the upload finished. Nothing was queued. Load the image again.")
    wait("Reviewing 1 of 3 — b.png")

    remove_queued_prompt(page, "Skip for now", "The decision left the queue before running. Try again.")
    wait("Reviewing 1 of 3 — b.png")

    # The review link stays in place in indexed mode. The picker must still work.
    def loader_mode(value):
        page.evaluate("""value => {
          const widgets = window.app.graph.getNodeById(2).widgets;
          widgets.find(w => w.name === "only").value = value;
          widgets.find(w => w.name === "index").value = 1;
        }""", value)

    loader_mode("not finished")
    button("Approve & continue").click()
    wait("No review result. Check the loader mode and press Run to refresh the queue.")
    assert button("Approve & continue").is_enabled()
    loader_mode("held for review")
    indexed = run.queue_current(page, mode, "indexed held photo", 120)
    assert indexed and "review" not in indexed["outputs"]["4"]["qa"][0]
    with page.expect_file_chooser(timeout=5000) as picker:
        button("Load image…").click()
    picker.value.set_files([])
    open_queue()
    wait("Reviewing 1 of 3 — b.png")

    # A matching crop arrived after inspection. The changed comparison needs a new decision.
    upload(batch + "/b", "b_1_before_00002_.png", png("white"), "output")
    button("Approve & continue").click()
    wait("The comparison matches the saved batch crop.")
    wait("Reviewing 1 of 3 — b.png")
    # An identical newer file arrived after inspection. An old click must not save it.
    upload(batch + "/b", "b_2_review_00002_.png", png("tan"), "output")
    button("Approve & continue").click()
    wait("The original hold reason wasn't saved. Check the photo and current scores.")
    wait("Reviewing 1 of 3 — b.png")
    assert not marker.count()
    button("Skip for now").click()
    wait("Reviewing 2 of 3 — d.png")
    assert marker.get_attribute("aria-pressed") == "false"
    check_original(open_queue(), "white", fallback=False)  # reload the template with no saved decisions
    wait("Reviewing 2 of 3 — d.png")
    wait("The comparison matches the saved batch crop.")
    # Fail each writer after the gate has actually executed. Neither failure may finish d.
    for node, field in (("6", "prefix"), ("5", "filename_prefix")):
        def fail_write(route):
            payload = route.request.post_data_json
            payload["prompt"][node]["inputs"][field] = "../invalid"
            route.continue_(post_data=json.dumps(payload))

        page.route("**/api/prompt", fail_write, times=1)
        button("Approve & continue").click()
        wait("Review stopped. Check the outputs and press Run to refresh the queue.")
        page.keyboard.press("Escape")
        assert not page.request.get(run.url + "/view", params={"type": "output", "subfolder": batch + "/d",
                                    "filename": "d_2_after_00001_.png"}).ok
        assert open_queue()["4"]["qa"][0]["review"]["filename"] == "d.png"
        wait("Reviewing 2 of 3 — d.png")

    # A gate can finish before a downstream save. Its provisional approval must never
    # replace the rollback when Save Image is interrupted in the same event turn.
    interrupted = str(uuid.uuid4())
    page.route("**/api/prompt", lambda route: route.fulfill(
        json={"prompt_id": interrupted, "number": 1, "node_errors": {}}), times=1)
    with page.expect_response("**/api/prompt"):
        button("Approve & continue").click()
    page.evaluate("""async ([id, previous]) => {
        const api = window.comfyAPI.api.api;
        const gate = window.app.nodeOutputs["4"].qa[0];
        // An earlier run of the same workflow must not cancel the pending decision.
        api.dispatchEvent(new CustomEvent("executed", {detail: {prompt_id: previous, node: "4",
          output: {qa: [gate]}}}));
        await new Promise(requestAnimationFrame);
        api.dispatchEvent(new CustomEvent("executed", {detail: {prompt_id: id, node: "4",
          output: {qa: [{...gate, state: "approved"}]}}}));
        api.dispatchEvent(new CustomEvent("execution_interrupted",
          {detail: {prompt_id: id, node_id: "5", node_type: "SaveImage", executed: ["4"]}}));
    }""", [interrupted, previous_prompt])
    wait("Review stopped. Check the outputs and press Run to refresh the queue.")
    wait("Reviewing 2 of 3 — d.png")
    button("Approve & continue").click()
    wait("Reviewing 3 of 3 — e.png")
    wait("The comparison matches the saved batch crop.")
    with page.expect_file_chooser() as picker:
        button("Load image…").click()
    picker.value.set_files({"name": batch + ".png", "mimeType": "image/png", "buffer": png("blue")})
    wait("Reviewing 1 of 3 — b.png")
    button("Skip for now").click()
    wait("Skipped for now. Press Run to resume review.")
    check_original(open_queue(), "gray", fallback=True)
    wait("Reviewing 1 of 3 — b.png")
    # A legacy Reroute must still deliver the loader's completion message.
    page.evaluate("""() => {
        const graph = window.app.graph, reroute = window.LiteGraph.createNode("Reroute");
        graph.add(reroute);
        graph.getNodeById(2).connect(6, reroute, 0);
        const gate = graph.getNodeById(4);
        reroute.connect(0, gate, gate.inputs.findIndex(i => i.name === "review"));
    }""")
    button("Approve & continue").click()
    wait("Review complete. All 3 approved.")
    for name, color, original in (("d", "tan", "white"), ("e", "blue", "black"), ("b", "tan", "gray")):
        response = page.request.get(run.url + "/view", params={"type": "output", "subfolder": f"{batch}/{name}",
                                    "filename": f"{name}_2_after_00001_.png"})
        assert response.ok and Image.open(io.BytesIO(response.body())).getpixel((0, 0)) == ImageColor.getrgb(color)
        response = page.request.get(run.url + "/view", params={"type": "output", "subfolder": f"{batch}/{name}/web",
                                    "filename": f"{name}_before.webp"})
        assert response.ok
        pixel = Image.open(io.BytesIO(response.body())).convert("RGB").getpixel((0, 0))
        assert all(abs(a - b) <= 2 for a, b in zip(pixel, ImageColor.getrgb(original))), (name, pixel)
    # A broken newest take must not block a later photo or fall back to an old take.
    upload(batch + "/c", "c_2_review_00001_.png", held, "output")
    upload(batch + "/c", "c_2_review_00002_.png", held[:40], "output")
    upload(batch, "f.png", scan, "input")
    upload(batch + "/f", "f_2_review_00001_.png", held, "output")
    assert open_queue()["4"]["qa"][0]["review"]["filename"] == "f.png"
    warning = "Could not read c_2_review_00002_.png. Check the files and press Run to retry."
    wait(warning)
    button("Approve & continue").click()
    wait("Review paused. " + warning)
    # A newer take of the finished photo a waits for a choice. Keeping the finished one settles it.
    upload(batch + "/a", "a_2_review_00001_.png", held, "output")
    retake = open_queue()["4"]["qa"][0]["review"]
    assert retake["filename"] == "a.png" and retake["finished"]
    button("Keep finished photo").click()
    wait("Review paused. " + warning)
    assert not page.request.get(run.url + "/view", params={"type": "output", "subfolder": batch + "/a",
                                "filename": "a_2_after_00002_.png"}).ok
    print(f"[{mode}] reviewed, skipped, resumed, approved and replaced held takes")
