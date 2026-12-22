"""Check what the editor scripts do around a run: your own photo in an example, a failed node, found corners, models in
subfolders. No sampler or model download."""
import json
import uuid

from check_review import png, upload_png


def check_own_photo(run, page, mode):
    """The result's name follows the photo, and a message offers to clear the texts that describe the sample."""
    own = "own_photo_" + uuid.uuid4().hex + ".png"
    upload_png(run, page, "", own, png("gray"), "input")
    name = own.removesuffix(".png").replace("_", "-")
    examples = [json.loads(next(run.examples_dir.glob(n + "_*.json")).read_text(encoding="utf-8")) for n in ("06", "09")]
    problem = page.evaluate("""async ([examples, own, name]) => {
      const a = window.app, wait = ms => new Promise(r => setTimeout(r, ms));
      const node = type => a.rootGraph.nodes.find(n => n.type === type);
      const widget = (type, w) => node(type).widgets.find(x => x.name === w);
      const photo = () => widget("LoadImage", "image"), named = () => widget("PhotoFinishOutputNames", "photo_name");
      const pick = file => { photo().value = file; photo().callback?.(file); };
      const message = () => [...document.querySelectorAll('[data-testid="toast"]')].find(t => t.textContent.includes("sample photo"));
      const facts = () => widget("PrimitiveStringMultiline", "value"), caption = () => widget("PhotoFinishWebExport", "caption");
      await a.loadGraphData(structuredClone(examples[0]), true, true, "own-photo");
      const sample = {file: photo().value, name: named().value, facts: facts().value, caption: caption().value};
      await wait(1500);
      if (message()) return "the sample itself gets the message";
      pick("clipspace/clipspace-painted-masked-1.png [input]");
      await wait(1500);
      if (message() || named().value !== sample.name) return "a mask painted on the sample counts as another photo";
      pick(own);
      for (const w of node("PhotoFinishOutputNames").widgets) w.beforeQueued?.({});
      if (named().value !== name) return `a run queued at once is named ${named().value}, expected ${name}`;
      await wait(1500);
      if (!message()) return "no message about the sample's texts";
      if (facts().value !== sample.facts) return "the texts changed before anyone asked";
      [...message().querySelectorAll("button")].find(b => b.textContent.trim() === "Clear them").click();
      await wait(1500);
      if (facts().value || caption().value) return `not cleared: ${facts().value} ${caption().value}`;
      if (message()) return "the message stayed after clearing";
      named().value = "grandma";
      pick(sample.file);
      await wait(1500);
      if (named().value !== "grandma") return "a typed name was replaced";
      await a.loadGraphData(structuredClone(examples[1]), true, true, "own-photo-bw");
      pick(own);
      await wait(1500);
      if (named().value !== name + "-bw") return `Example 09 is named ${named().value}, expected ${name}-bw`;
      message()?.querySelector('[data-testid="toast-close"]').click();
      await wait(1500);
      if (message()) return "the message came back after it was closed";
    }""", [examples, own, name])
    assert not problem, problem
    print(f"[{mode}] own photo: name, message and clearing passed")


def check_failures(run, page, mode):
    """A failed node says why, also when another workflow's tab is open, and the next run starts clean."""
    problem = page.evaluate("""async () => {
      const a = window.app, api = window.comfyAPI.api.api, wait = ms => new Promise(r => setTimeout(r, ms));
      const send = (type, detail) => api.dispatchEvent(new CustomEvent(type, {detail}));
      const fail = (graph, node, reason) => send("execution_error", {prompt_id: crypto.randomUUID(), workflow_id: graph.id,
        node_id: String(node.id), node_type: node.type, exception_message: reason, exception_type: "ValueError",
        traceback: [], executed: []});
      const types = ["PhotoFinishOutputNames", "PhotoFinishQAGate", "PhotoFinishPerspectiveCorrect", "PhotoFinishFaceIdentityCheck"];
      const open = async (name, id) => {
        await a.loadGraphData({id, last_node_id: 0, last_link_id: 0, nodes: [], links: [], groups: [], version: 0.4}, true, true, name);
        const nodes = types.map((t, i) => { const n = LiteGraph.createNode(t); n.pos = [i * 500, 0]; a.rootGraph.add(n); return n; });
        await wait(300);
        return {graph: a.rootGraph, nodes};
      };
      const said = (n) => n.type === types[0] ? n.widgets.find(w => w.name === "preview_text").value
        : n.widgets.find(w => ["approval", "corners"].includes(w.name)).element.textContent;
      const {graph, nodes: [names, gate, corners, faces]} = await open("failures", crypto.randomUUID());
      for (const node of [names, gate, corners]) {
        fail(graph, node, "Reason for " + node.type);
        await wait(700);
        if (!said(node).includes("Reason for " + node.type)) return `${node.type} doesn't say why it failed`;
        send("execution_start", {prompt_id: "next", workflow_id: graph.id});
        await wait(700);
        if (said(node).includes("Reason for")) return `${node.type} still shows the last run's failure`;
      }
      fail(graph, faces, "Reason in a message");
      await wait(300);
      if (![...document.querySelectorAll('[data-testid="toast"]')].some(t => t.textContent.includes("Reason in a message"))) {
        return "no message for a node without a report box";
      }
      await open("another", crypto.randomUUID());
      fail(graph, names, "In the background");
      await wait(300);
      if (a.rootGraph.nodes.some(n => n.type === types[0] && said(n).includes("background"))) return "the failure shows in the wrong tab";
    }""")
    assert not problem, problem
    page.get_by_role("tab", name="failures").last.click()
    page.wait_for_function("""() => app.rootGraph.nodes.find(n => n.type === "PhotoFinishOutputNames")?.widgets
        .find(w => w.name === "preview_text")?.value.includes("In the background")""", timeout=15000)
    page.evaluate("() => window.app.extensionManager.toast.dismissAll?.()")
    print(f"[{mode}] failure messages passed")


def check_use_corners(run, page, mode):
    """The editor shows an auto mode's crop before a run, and Use these corners turns it into manual corners."""
    prompt = {
        "1": {"class_type": "LoadImage", "inputs": {"image": "albuquerque_pennies_1974.jpg"}},
        "2": {"class_type": "PhotoFinishPerspectiveCorrect",
              "inputs": {"image": ["1", 0], "corners": "", "aspect_ratio": "auto (average edge lengths)",
                         "margin": 0, "corners_mode": "auto: print"}},
        "3": {"class_type": "PreviewImage", "inputs": {"images": ["2", 0]}},
    }
    page.evaluate("async p => await window.app.loadApiJson(p, 'use-corners')", prompt)
    button = "() => [...app.rootGraph.getNodeById(2).widgets.find(w => w.name === 'corners').element.querySelectorAll('button')].find(b => b.textContent === 'Use these corners')"
    page.wait_for_function(f"() => ({button})().style.display !== 'none'", timeout=30000)
    # The straightened preview, which a worker makes, has the size the run will give.
    preview = page.evaluate("""async () => {
      const store = document.querySelector("#vue-app").__vue_app__.config.globalProperties.$pinia._s.get("nodeOutput");
      for (let i = 0; i < 100; i++) {
        const file = store.getNodeOutputs(app.rootGraph.getNodeById(2))?.images?.[0];
        if (file) {
          const photo = await createImageBitmap(await (await fetch("/api/view?" + new URLSearchParams(file))).blob());
          return [photo.width, photo.height];
        }
        await new Promise(r => setTimeout(r, 300));
      }
    }""")
    assert preview, "no straightened preview before a run"
    entry = run.queue_current(page, mode, "use corners", 120)
    assert entry
    found = entry["outputs"]["2"]["corner_pin_detected"][0]["corners"]
    assert f"{preview[0]}x{preview[1]}," in entry["outputs"]["2"]["text"][0], (preview, entry["outputs"]["2"]["text"])

    # A fresh copy again, so the corners can only come from before a run.
    page.evaluate("async p => await window.app.loadApiJson(p, 'use-corners-early')", prompt)
    page.wait_for_function(f"() => ({button})().style.display !== 'none'", timeout=30000)
    page.evaluate(f"() => ({button})().click()")
    values = page.evaluate("""() => Object.fromEntries(app.rootGraph.getNodeById(2).widgets.map(w => [w.name, w.value]))""")
    assert values["corners_mode"] == "manual" and json.loads(values["corners"]) == found, (values, found)
    print(f"[{mode}] corners shown before a run match the run and became manual ones")


def check_model_subfolders(run, page, mode):
    """A model kept in a subfolder is selected as its workflow opens; anything unclear stays as it was saved."""
    problem = page.evaluate("""async () => {
      const spec = LiteGraph.registered_node_types.UNETLoader.nodeData.input.required.unet_name;
      const list = Array.isArray(spec[0]) ? spec[0] : spec[1].options;
      const original = [...list];
      list.splice(0, list.length, "fibo/kept.safetensors", "a/twice.safetensors", "b/twice.safetensors", "root.safetensors");
      const cases = [["kept.safetensors", "fibo/kept.safetensors"], ["other\\\\kept.safetensors", "fibo/kept.safetensors"],
        ["twice.safetensors", "twice.safetensors"], ["root.safetensors", "root.safetensors"],
        ["old/root.safetensors", "root.safetensors"], ["gone.safetensors", "gone.safetensors"]];
      const loader = (name, i) => ({id: i + 1, type: "UNETLoader", pos: [0, i * 120], size: [300, 82], flags: {}, order: i,
        mode: 0, inputs: [], outputs: [{name: "MODEL", type: "MODEL", links: null}], properties: {},
        widgets_values: [name, "default"]});
      const names = {id: 99, type: "PhotoFinishOutputNames", pos: [400, 0], size: [300, 300], flags: {}, order: 9, mode: 0,
        properties: {}};
      const open = async (extra) => {
        await app.loadGraphData({id: crypto.randomUUID(), last_node_id: 99, last_link_id: 0, links: [], groups: [],
          version: 0.4, nodes: [...cases.map(([name], i) => loader(name, i)), ...extra]}, true, true, "models-" + extra.length);
        return cases.map((_, i) => app.rootGraph.getNodeById(i + 1).widgets.find(w => w.name === "unet_name").value);
      };
      try {
        const selected = await open([names]);
        for (const [i, [saved, want]] of cases.entries()) {
          if (selected[i] !== want) return `${saved} opened as ${selected[i]}, expected ${want}`;
        }
        const others = await open([]);
        if (others.some((name, i) => name !== cases[i][0])) return "changed a workflow without a node of this pack";
      } finally {
        list.splice(0, list.length, ...original);
      }
    }""")
    page.keyboard.press("Escape")
    assert not problem, problem
    print(f"[{mode}] models in subfolders passed")


def check_vision_loader(run, page, mode):
    """Choosing claude bypasses the vision model's loader, with a message, and choosing local turns it back on."""
    example = json.loads(next(run.examples_dir.glob("06_*.json")).read_text(encoding="utf-8"))
    problem = page.evaluate("""async example => {
      const a = window.app, wait = ms => new Promise(r => setTimeout(r, ms));
      const prompt = () => a.rootGraph.nodes.find(n => n.type === "PhotoFinishFiboEditPrompt");
      const provider = () => prompt().widgets.find(w => w.name === "provider");
      const loader = () => prompt().getInputNode(prompt().inputs.findIndex(i => i.name === "clip"));
      const local = provider => provider.options.values.find(v => v !== "claude");
      const choose = value => { provider().value = value; provider().callback?.(value); };
      const message = text => [...document.querySelectorAll('[data-testid="toast"]')].some(t => t.textContent.includes(text));
      await a.loadGraphData(structuredClone(example), true, true, "vision-loader");
      const own = local(provider());
      choose("claude");
      await wait(400);
      if (loader().mode !== 4) return "choosing claude leaves the loader active";
      if (!message("Bypassed")) return "the loader is bypassed without a message";
      const {output} = await a.graphToPrompt();
      if (output[String(loader().id)] || "clip" in output[String(prompt().id)].inputs) return "the loader is still in the prompt";
      const saved = a.rootGraph.serialize();
      await a.loadGraphData(structuredClone(saved), true, true, "vision-loader-saved");
      choose(own);
      await wait(400);
      if (loader().mode !== 0) return "choosing local again, after saving, leaves the loader bypassed";
      loader().mode = 4;
      choose("claude");
      choose(own);
      if (loader().mode !== 4) return "a loader bypassed by hand was turned on";
      loader().mode = 0;
      const other = LiteGraph.createNode("CLIPTextEncode");
      a.rootGraph.add(other);
      if (!loader().connect(0, other, other.inputs.findIndex(i => i.name === "clip"))) return "the test could not connect a second node";
      choose("claude");
      if (loader().mode !== 0) return "a loader that another node needs was bypassed";
      const opened = structuredClone(example);
      const node = opened.nodes.find(n => n.type === "PhotoFinishFiboEditPrompt");
      node.widgets_values_named.provider = "claude";
      node.widgets_values = node.widgets_values.map(v => v === own ? "claude" : v);
      await a.loadGraphData(opened, true, true, "vision-loader-opened");
      await wait(400);
      if (provider().value !== "claude" || loader().mode !== 0) return "opening a workflow changed the loader";
    }""", example)
    page.evaluate("() => window.app.extensionManager.toast.dismissAll?.()")
    page.keyboard.press("Escape")
    assert not problem, problem
    print(f"[{mode}] vision model loader follows the provider")
