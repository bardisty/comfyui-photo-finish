"""Exercise Examples 07 and 07b in the editor without a sampler."""
import copy
import json
import uuid

from check_review import png, remove_queued_prompt, upload_png


def open_example_07(run, page, batch, tab):
    """Keep the template's real loader, shared output folder, restoration save, gate, save branches and web export.
    A seeded noise filter stands in for the sampler so the gate's new seed button also works."""
    workflow = json.loads(next(run.examples_dir.glob("07_*.json")).read_text(encoding="utf-8"))
    page.evaluate("""async ([data, batch, tab]) => {
      const a = window.app;
      await a.loadGraphData(data, true, true, tab);
      const g = a.graph, node = id => g.getNodeById(id);
      for (const n of [...g.nodes]) {
        if (![3, 6, 21, 27, 28, 29, 30, 31, 38, 40].includes(+n.id)) g.remove(n);
      }
      const set = (id, name, value) => node(id).widgets.find(w => w.name === name).value = value;
      set(38, "value", batch);
      set(3, "folder", batch);
      set(27, "auto_approve_faces", 0);
      const noise = window.LiteGraph.createNode("ImageAddNoise");
      g.add(noise);
      node(3).connect(0, noise, 0);
      noise.connect(0, node(21), 0);
      node(3).connect(0, node(21), 1);
      node(21).connect(0, node(27), 0);
      node(3).connect(0, node(31), 0);
      a.canvas.ds.scale = 0.9;
      a.canvas.ds.offset = [450 - node(27).pos[0], 90 - node(27).pos[1]];
      a.canvas.setDirty(true, true);
    }""", [workflow, batch, tab])
    page.keyboard.press("Escape")


def restored_again(entry, sampler):
    """Whether the sampler ran. Otherwise its result came from ComfyUI's cache or, when RAM was low, from disk."""
    cached = any(m == "execution_cached" and sampler in d["nodes"] for m, d in entry["status"]["messages"])
    return not cached and not entry["outputs"]["21"]["text"][0].startswith("Reused ")


def check_batch(run, page, mode):
    batch = "photo_finish_batch_" + uuid.uuid4().hex
    scan = png("gray")
    for name in ("a", "b"):
        upload_png(run, page, batch, name + ".png", scan, "input")
    upload_png(run, page, batch + "/a", "a_2_review_00001_.png", png("white"), "output")
    upload_png(run, page, batch + "/a", "a_2_review_00002_.png", scan[:45], "output")

    open_example_07(run, page, batch, "batch-resume")
    held = run.queue_current(page, mode, "retry damaged hold", 120)
    assert held and "a_2_review_00002_.png" in str(held["outputs"]["3"]["text"])
    assert held["outputs"]["30"]["images"][0]["filename"] == "a_2_review_00003_.png"
    assert "28" not in held["outputs"]

    def replay(action):
        with page.expect_response("**/api/prompt") as reply:
            page.get_by_role("button", name=action, exact=True).first.click()
        return run.wait_for_entry(reply.value.json()["prompt_id"], 120)

    # The index has advanced. Both gate actions still need the cached load for a.
    # Simulate a button click before Save Image completes and the prompt enters history.
    history_url = "**/api/history/" + held["prompt"][1]
    page.route(history_url, lambda route: route.fulfill(json={}))
    page.route("**/api/queue", lambda route: route.fulfill(json={"queue_running": [held["prompt"]], "queue_pending": []}))
    try:
        retake = replay("New seed & run")
    finally:
        page.unroute(history_url)
        page.unroute("**/api/queue")
    assert retake["prompt"][2]["3"]["inputs"]["index"] == 0
    assert retake["prompt"][2]["3"]["inputs"]["batch_run"] == held["prompt"][2]["3"]["inputs"]["batch_run"]
    assert retake and retake["outputs"]["30"]["images"][0]["filename"] == "a_2_review_00004_.png"
    assert retake["outputs"]["27"]["qa"][0]["key"] != held["outputs"]["27"]["qa"][0]["key"]
    remove_queued_prompt(page, "Approve & continue", "The run left the queue before reaching this gate. Try again.")
    # ComfyUI drops cached results when RAM runs low. The photo on screen is saved as held by now, and the loader must
    # still load it for the gate's button, not skip it like a plain run.
    assert page.request.post(run.url + "/free", data={"free_memory": True}).ok
    page.wait_for_timeout(1500)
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
    prompt["3"].get("_meta", {}).pop("photo_finish_replay", None)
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
    sampler = next(k for k, n in prompt.items() if n["class_type"] == "ImageAddNoise")
    assert not restored_again(retried, sampler)
    already_finished(submit())
    retry_prompt = copy.deepcopy(prompt)
    # Leave c held, then point the same workflow at an album with unrelated b and c scans.
    upload_png(run, page, batch, "c.png", scan, "input")
    loader = prompt["3"]["inputs"]
    loader["index"] = 2
    prompt["27"]["inputs"]["approval"] = ""
    assert submit()["outputs"]["30"]["images"][0]["filename"] == "c_2_review_00001_.png"
    other = batch + "_other"
    for name in ("b", "c"):
        upload_png(run, page, other, name + ".png", png("blue"), "input")
    loader.update(folder=other, index=0)
    wrong = submit()["outputs"]
    assert "source mismatch" in wrong["3"]["text"][0] and "27" not in wrong
    loader.update(only="held for review", index=1)
    assert "source mismatch" in submit()["outputs"]["3"]["text"][0]
    loader.update(only="review queue")
    paused = submit()["outputs"]["3"]["review_done"][0]
    assert paused.startswith("Review paused.") and "c.png (source mismatch)" in paused

    # Run the shipped 07b template against this batch. Opening it must not queue the restoration.
    report = json.loads((run.examples_dir / "07b_check_batch_status.json").read_text(encoding="utf-8"))
    node = next(n for n in report["nodes"] if n["type"] == "PhotoFinishBatchStatus")
    node["widgets_values"] = [batch, batch]
    node["widgets_values_named"].update(folder=batch, output_folder=batch)
    page.evaluate("async data => await window.app.loadGraphData(data, true, true, 'batch-status')", report)

    def status():
        entry = run.queue_current(page, mode, "batch status", 120)
        node_id = str(node["id"])
        assert entry and set(entry["prompt"][2]) == set(entry["outputs"]) == {node_id}
        text = entry["outputs"][node_id]["text"][0]
        page.wait_for_function("""([id, s]) => window.app.graph.getNodeById(id).widgets
            .find(w => w.name === "preview_text")?.value === s""", arg=[node["id"], text])
        return text

    first = status()
    assert "3 photos, 2 finished, 1 awaiting review" in first and "0 finished with missing" in first
    assert "a.png — finished — unverified source" in first and "1 with unverified sources" in first
    # A fast report can arrive before the queue reply associates the prompt with a tab.
    # A different workflow can have a Batch Status node with the same node id.
    assert page.evaluate("""id => {
      const graph = window.app.rootGraph, api = window.comfyAPI.api.api;
      const send = (workflow_id, text) => api.dispatchEvent(new CustomEvent("executed", {detail: {
        workflow_id, prompt_id: crypto.randomUUID(), node: String(id), output: {text: [text]}
      }}));
      send(graph.id, "early report");
      send(crypto.randomUUID(), "other workflow");
      return graph.getNodeById(id).widgets.find(w => w.name === "preview_text").value;
    }""", node["id"]) == "early report"

    upload_png(run, page, batch, "d.png", scan, "input")
    assert "[3] d.png — unprocessed" in status()
    page.evaluate("""([id, f]) => window.app.graph.getNodeById(id).widgets.find(w => w.name === "folder").value = f""",
                  [node["id"], other])
    assert "2 mismatched" in status()
    # Even with the same cached loader, a retake must validate the destination again
    # if another album has claimed the previously unmarked output folder.
    loader.update(folder=batch, index=0, only="every photo")
    assert "30" in submit()["outputs"]
    upload_png(run, page, batch + "/a", ".photo-finish-source.sha256", b"0" * 64, "output")
    noise = next(n for n in prompt.values() if n["class_type"] == "ImageAddNoise")
    noise["inputs"]["seed"] += 1
    conflict = submit()
    assert any(m == "execution_error" and d["node_id"] == "6" and "source mismatch" in d["exception_message"]
               for m, d in conflict["status"]["messages"])
    check_editor_retry(run, page, retry_prompt, batch + "_retry", scan, sampler)
    print(f"[{mode}] batch resume, approval replay, export retry, source checks and status passed")


def check_editor_retry(run, page, prompt, batch, scan, sampler):
    # Send the same graph through the editor's queue wrapper, keeping the seed
    # and index fixed while a downstream export fails and is then corrected.
    for name in ("a", "b"):
        upload_png(run, page, batch, name + ".png", scan, "input")
    prompt["3"]["inputs"]["folder"] = batch
    prompt["38"]["inputs"]["value"] = batch
    prefix = prompt["31"]["inputs"]["prefix"]

    def queue(index, value):
        prompt["3"]["inputs"]["index"] = index
        prompt["31"]["inputs"]["prefix"] = value
        pid = page.evaluate("""async output => {
            const api = window.comfyAPI.api.api;
            const result = await api.queuePrompt(0, {output, workflow: window.app.graph.serialize()});
            return result.prompt_id;
        }""", prompt)
        return run.wait_for_entry(pid, 120)

    for index in (0, 1):
        failed = queue(index, "../invalid")
        assert any(m == "execution_error" and d["node_id"] == "31" for m, d in failed["status"]["messages"])
        if index == 1:
            # Another job may have finished this photo before the retry.
            upload_png(run, page, batch + "/b", "b_2_after_00001_.png", scan, "output")
        retried = queue(index, prefix)
        assert retried["status"]["status_str"] == "success"
        if index == 0:
            assert retried["outputs"]["28"]["images"][0]["filename"] == "a_2_after_00001_.png"
            assert not restored_again(retried, sampler)
        else:
            assert "already finished" in str(retried["outputs"]["3"]["text"])
            assert "28" not in retried["outputs"] and "31" not in retried["outputs"]

    # A previous approval makes the gate cacheable. A successful hold must
    # still be regenerated when the newest take on disk becomes unreadable.
    upload_png(run, page, batch, "c.png", png("tan"), "input")
    held = queue(2, prefix)
    assert held["outputs"]["30"]["images"][0]["filename"] == "c_2_review_00001_.png"
    upload_png(run, page, batch + "/c", "c_2_review_00002_.png", scan[:45], "output")
    resumed = queue(2, prefix)
    assert "Generating a new take" in resumed["outputs"]["3"]["text"][0]
    assert resumed["outputs"]["30"]["images"][0]["filename"] == "c_2_review_00003_.png"


def check_folder(run, page, mode):
    """Queue folder runs what still needs it, and a photo marked for retake gets a new seed."""
    batch = "photo_finish_folder_" + uuid.uuid4().hex
    for name in ("a", "b", "c"):
        upload_png(run, page, batch, name + ".png", png("gray"), "input")
    upload_png(run, page, batch + "/a", "a_2_after_00001_.png", png("white"), "output")
    state = """() => {
      const g = window.app.graph, noise = g.nodes.find(n => n.type === "ImageAddNoise");
      const w = (node, name) => node.widgets.find(w => w.name === name);
      return [w(g.getNodeById(3), "index").value, w(noise, "seed").value];
    }"""

    def queue_folder(only="not finished"):
        """Press the button. The runs it sent, as (index, seed, saved review file, whether the restoration was reused)."""
        replies = []

        def collect(response):
            if response.url.endswith("/prompt") and response.request.method == "POST":
                replies.append(response)

        page.on("response", collect)
        page.evaluate("""only => {
          const g = window.app.graph, noise = g.nodes.find(n => n.type === "ImageAddNoise");
          const w = (node, name) => node.widgets.find(w => w.name === name);
          w(g.getNodeById(3), "only").value = only;
          w(g.getNodeById(3), "index").value = 5;
          w(noise, "seed").value = 7;
          w(noise, "control_after_generate").value = "fixed";
          w(g.getNodeById(3), "queue_folder").callback();
        }""", only)
        page.wait_for_function("""() => window.app.graph.getNodeById(3).widgets.find(w => w.name === "queue_folder")
            .label === "Queue folder" """, timeout=60000)
        page.remove_listener("response", collect)
        assert page.evaluate(state) == [5, 7], "Queue folder left the index or the seed changed"
        runs = []
        for reply in replies:
            entry = run.wait_for_entry(reply.json()["prompt_id"], 120)
            prompt = entry["prompt"][2]
            assert prompt["3"]["_meta"]["photo_finish_folder"] == {"folder": batch, "only": only, "output_folder": batch}
            seed = next(n["inputs"]["seed"] for n in prompt.values() if n["class_type"] == "ImageAddNoise")
            report = entry["outputs"]["21"]["text"][0]
            assert report.startswith(("Saved ", "Reused ")), report
            runs.append((prompt["3"]["inputs"]["index"], seed, entry["outputs"]["30"]["images"][0]["filename"],
                         report.startswith("Reused ")))
        return runs

    open_example_07(run, page, batch, "queue-folder")
    assert queue_folder() == [(1, 7, "b_2_review_00001_.png", False), (2, 7, "c_2_review_00001_.png", False)]
    assert queue_folder() == []

    review = json.loads(next(run.examples_dir.glob("10_*.json")).read_text(encoding="utf-8"))
    for node in review["nodes"]:
        if node["type"] in ("PhotoFinishLoadPhotoFromFolder", "PrimitiveString"):
            key = "folder" if node["type"] == "PhotoFinishLoadPhotoFromFolder" else "value"
            node["widgets_values"][0] = node["widgets_values_named"][key] = batch
    page.evaluate("""async data => {
      const a = window.app;
      await a.loadGraphData(data, true, true, "queue-folder-review");
      const gate = a.graph.getNodeById(4);
      a.canvas.ds.scale = 0.9;
      a.canvas.ds.offset = [450 - gate.pos[0], 90 - gate.pos[1]];
      a.canvas.setDirty(true, true);
    }""", review)
    page.keyboard.press("Escape")
    assert page.evaluate("() => window.app.graph.getNodeById(2).widgets.find(w => w.name === 'queue_folder').hidden")
    assert run.queue_current(page, mode, "review the folder", 120)

    def decide(action, then):
        page.get_by_role("button", name=action, exact=True).first.click()
        page.get_by_text(then).first.wait_for(timeout=60_000)

    page.get_by_text("Reviewing 1 of 2 — b.png").first.wait_for(timeout=60_000)
    decide("Mark for retake", "Reviewing 2 of 2 — c.png")
    decide("Approve & continue", "Review complete. 1 approved, 1 marked for retake.")

    open_example_07(run, page, batch, "queue-folder-again")
    (index, seed, file, reused), = queue_folder()
    assert (index, file, reused) == (1, "b_2_review_00002_.png", False) and seed != 7
    assert queue_folder() == [], "the new take waits for review, so nothing is left to run"
    # The whole folder again. a's result came from elsewhere, c has its first restoration, and b keeps its retake.
    again = [(0, 7, "a_2_review_00001_.png", False), (1, seed, "b_2_review_00003_.png", True), (2, 7, "c_2_review_00002_.png", True)]
    assert queue_folder("every photo") == again
    print(f"[{mode}] queue folder, retake, own seed and reused restorations passed")
