"""Exercise Example 07's resume and save paths in the editor without a sampler."""
import json
import uuid

from check_review import png, upload_png


def check_batch(run, page, mode):
    batch = "photo_finish_batch_" + uuid.uuid4().hex
    scan = png("gray")
    for name in ("a", "b"):
        upload_png(run, page, batch, name + ".png", scan, "input")
    upload_png(run, page, batch + "/a", "a_2_review_00001_.png", png("white"), "output")
    upload_png(run, page, batch + "/a", "a_2_review_00002_.png", scan[:45], "output")

    # Keep the template's real loader, shared output folder, gate, save branches and web export.
    # A seeded noise filter stands in for the sampler so the gate's retake button also works.
    workflow = json.loads(next((run.pack / "examples").glob("07_*.json")).read_text(encoding="utf-8"))
    page.evaluate("""async ([data, batch]) => {
      const a = window.app;
      await a.loadGraphData(data, true, true, "batch-resume");
      const g = a.graph, node = id => g.getNodeById(id);
      for (const n of [...g.nodes]) {
        if (![3, 6, 27, 28, 29, 30, 31, 38, 40].includes(+n.id)) g.remove(n);
      }
      const set = (id, name, value) => node(id).widgets.find(w => w.name === name).value = value;
      set(38, "value", batch);
      set(3, "folder", batch);
      set(27, "auto_approve_faces", 0);
      const noise = window.LiteGraph.createNode("ImageAddNoise");
      g.add(noise);
      node(3).connect(0, noise, 0);
      noise.connect(0, node(27), 0);
      node(3).connect(0, node(31), 0);
      a.canvas.ds.scale = 0.9;
      a.canvas.ds.offset = [450 - node(27).pos[0], 90 - node(27).pos[1]];
      a.canvas.setDirty(true, true);
    }""", [workflow, batch])
    page.keyboard.press("Escape")
    held = run.queue_current(page, mode, "retry damaged hold", 120)
    assert held and "a_2_review_00002_.png" in str(held["outputs"]["3"]["text"])
    assert held["outputs"]["30"]["images"][0]["filename"] == "a_2_review_00003_.png"
    assert "28" not in held["outputs"]

    def replay(action):
        with page.expect_response("**/api/prompt") as reply:
            page.get_by_role("button", name=action, exact=True).first.click()
        return run.wait_for_entry(reply.value.json()["prompt_id"], 120)

    # The index has advanced. Both gate actions still need the cached load for a.
    retake = replay("New seed & run")
    assert retake and retake["outputs"]["30"]["images"][0]["filename"] == "a_2_review_00004_.png"
    assert retake["outputs"]["27"]["qa"][0]["key"] != held["outputs"]["27"]["qa"][0]["key"]
    approved = replay("Approve & continue")
    assert approved and approved["outputs"]["28"]["images"][0]["filename"] == "a_2_after_00001_.png"
    assert "31" in approved["outputs"] and "30" not in approved["outputs"]

    def already_finished(entry):
        assert entry and "already finished" in str(entry["outputs"]["3"]["text"])
        assert not {"27", "28", "30", "31"}.intersection(entry["outputs"])

    page.evaluate("""() => window.app.graph.getNodeById(3).widgets.find(w => w.name === "index").value = 0""")
    already_finished(run.queue_current(page, mode, "resume in same session", 120))

    # Submit the same approved pixels for b via the API, without the editor or any cached fingerprints.
    prompt = approved["prompt"][2]
    # An independent Save Image can appear to work if the executor happens to schedule it last.
    assert prompt["28"]["inputs"]["images"] == ["40", 0]
    assert prompt["40"]["inputs"]["condition"] == ["31", 2]
    for node in prompt.values():
        node.pop("is_changed", None)
    prompt["3"]["inputs"].pop("batch_run", None)
    prompt["3"]["inputs"]["index"] = 1
    prompt["3"]["inputs"]["control_after_generate"] = "fixed"  # ignore extra editor fields as before

    def submit():
        response = page.request.post(run.url + "/prompt", data={"prompt": prompt})
        assert response.ok, response.text()
        return run.wait_for_entry(response.json()["prompt_id"], 120)

    prefix = prompt["31"]["inputs"]["prefix"]
    prompt["31"]["inputs"]["prefix"] = "../invalid"
    failed = submit()
    assert failed and any(m == "execution_error" and d["node_id"] == "31" for m, d in failed["status"]["messages"])
    assert not page.request.get(run.url + "/view", params={"type": "output", "subfolder": batch + "/b",
                                "filename": "b_2_after_00001_.png"}).ok
    prompt["31"]["inputs"]["prefix"] = prefix
    retried = submit()
    assert retried and retried["outputs"]["28"]["images"][0]["filename"] == "b_2_after_00001_.png"
    already_finished(submit())
    print(f"[{mode}] batch resume, approval replay and export retry passed")
