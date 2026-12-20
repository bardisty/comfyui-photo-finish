"""Exercise Example 10 in the real editor, without running a sampler or downloading models."""
import hashlib
import io
import json
import uuid

from PIL import Image, ImageColor, PngImagePlugin


def png(color, held=False):
    im = Image.new("RGB", (240, 180), color)
    info = PngImagePlugin.PngInfo()
    if held:
        # Simulate a tiny, unscored reconstruction. Include the original batch decision.
        key = hashlib.sha256(b"(180, 240, 3)" + im.tobytes()).hexdigest()
        record = dict(color="colorized", damaged=0.1, faces_taken_whole=1, repair=None, protected=None,
                      padding=False, fit="stretch", match=0.9, reconstructed_faces=[[0.3, 0.2, 0.5, 0.5]])
        info.add_text("photo_finish_color_only", json.dumps({key: record}))
        info.add_text("photo_finish_held_because", json.dumps({key: ["Color Only reconstructed 1 face"]}))
    buf = io.BytesIO()
    im.save(buf, format="PNG", pnginfo=info)
    return buf.getvalue()


def check_review(run, page, mode):
    batch = "photo_finish_test_" + uuid.uuid4().hex

    def upload(subfolder, name, data, kind):
        response = page.request.post(run.url + "/upload/image", multipart={
            "type": kind, "subfolder": subfolder,
            "image": {"name": name, "mimeType": "image/png", "buffer": data}})
        assert response.ok and response.json()["name"] == name

    # Identical images are deliberate. The approval of one must never apply to another.
    scan, held = png("gray"), png("tan", held=True)
    for name in ("a", "b", "c", "d", "e"):
        upload(batch, name + ".png", scan, "input")
        if name in ("b", "d", "e"):
            upload(f"{batch}/{name}", name + "_2_review_00001_.png", held, "output")
    upload(batch + "/a", "a_2_after_00001_.png", scan, "output")
    workflow = json.loads(next((run.pack / "examples").glob("10_*.json")).read_text(encoding="utf-8"))
    for node in workflow["nodes"]:
        if node["type"] in ("PhotoFinishLoadPhotoFromFolder", "PrimitiveString"):
            key = "folder" if node["type"] == "PhotoFinishLoadPhotoFromFolder" else "value"
            node["widgets_values"][0] = node["widgets_values_named"][key] = batch

    def open_queue():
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
        assert run.queue_current(page, mode, "review queue", 120)

    def wait(text):
        page.get_by_text(text, exact=True).first.wait_for(timeout=60_000)

    def button(text):
        return page.get_by_role("button", name=text, exact=True).first

    open_queue()
    wait("Reviewing 1 of 3 — b.png")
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
    # An identical newer file arrived after inspection. An old click must not save it.
    upload(batch + "/b", "b_2_review_00002_.png", png("tan"), "output")
    button("Approve & continue").click()
    wait("The original hold reason wasn't saved. Check the photo and current scores.")
    wait("Reviewing 1 of 3 — b.png")
    assert not marker.count()
    button("Skip for now").click()
    wait("Reviewing 2 of 3 — d.png")
    assert marker.get_attribute("aria-pressed") == "false"
    open_queue()  # reload the template with no saved decisions
    wait("Reviewing 2 of 3 — d.png")
    # An interrupted save must leave this photo open. No real output is written here.
    interrupted = str(uuid.uuid4())
    page.route("**/api/prompt", lambda route: route.fulfill(
        json={"prompt_id": interrupted, "number": 1, "node_errors": {}}), times=1)
    with page.expect_response("**/api/prompt"):
        button("Approve & continue").click()
    page.evaluate("""id => {
        const api = window.comfyAPI.api.api;
        api.dispatchEvent(new CustomEvent("execution_interrupted",
          {detail: {prompt_id: id, node_id: "5", node_type: "SaveImage", executed: ["4"]}}));
    }""", interrupted)
    wait("Review stopped. Check the outputs and press Run to refresh the queue.")
    wait("Reviewing 2 of 3 — d.png")
    button("Approve & continue").click()
    wait("Reviewing 3 of 3 — e.png")
    with page.expect_file_chooser() as picker:
        button("Load image…").click()
    picker.value.set_files({"name": batch + ".png", "mimeType": "image/png", "buffer": png("blue")})
    wait("Reviewing 1 of 3 — b.png")
    button("Skip for now").click()
    wait("Skipped for now. Press Run to resume review.")
    open_queue()
    wait("Reviewing 1 of 3 — b.png")
    button("Approve & continue").click()
    wait("Review complete. All 3 approved.")
    for name, color in (("d", "tan"), ("e", "blue"), ("b", "tan")):
        response = page.request.get(run.url + "/view", params={"type": "output", "subfolder": f"{batch}/{name}",
                                    "filename": f"{name}_2_after_00001_.png"})
        assert response.ok and Image.open(io.BytesIO(response.body())).getpixel((0, 0)) == ImageColor.getrgb(color)
    print(f"[{mode}] reviewed, skipped, resumed, approved and replaced held takes")
