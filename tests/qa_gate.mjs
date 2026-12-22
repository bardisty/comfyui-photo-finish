import assert from "node:assert/strict";
import { webcrypto as crypto } from "node:crypto";

class Element extends EventTarget {
  constructor() {
    super();
    this.children = [];
    this.style = {};
    this.clientWidth = this.clientHeight = 0;
  }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children = items; }
  setAttribute(key, value) { this[key] = value; }
  getBoundingClientRect() { return { width: 0, height: 0 }; }
  getContext() { return new Proxy({}, { get: () => () => ({ width: 0 }) }); }
  click() { this.dispatchEvent(new Event("click")); }
}
const document = { createElement: () => new Element(), querySelectorAll: () => [] };
const window = globalThis;
class Image {}
class FormData { append() {} }
class ResizeObserver { observe() {} }

const history = {};
const api = new EventTarget();
api.apiURL = path => path;
api.fetchApi = async path => path === "/upload/image" ? {
  status: 200, json: async () => ({ name: "replacement.png", subfolder: "photofinish_qa" }),
} : ({
  ok: true,
  json: async () => path === "/queue" ? { queue_pending: [], queue_running: [] } : history,
});
api.queuePrompt = async () => api.submit();
const app = {
  registerExtension(ext) { this.extension = ext; },
  async queuePrompt() { await api.queuePrompt(0, { workflow: {}, output: {} }); },
  extensionManager: { toast: { info: () => 1, dismiss() {} } },
};

const onFailure = () => {}; // js/run_info.js

// INSERT EXTENSION

const tick = () => new Promise(resolve => setTimeout(resolve, 0));
const emit = (type, detail) => api.dispatchEvent(Object.assign(new Event(type), { detail }));
function result(id, key, state) {
  const qa = [{ key, state, faces: [], report: [], result: { filename: key } }];
  emit("executed", { node: "29", prompt_id: id, output: { qa } });
}

function panel(id, review = false) {
  const seed = { name: "seed", value: 123 };
  const sampler = { id: 10, comfyClass: "KSampler", inputs: [], widgets: [seed] };
  const loader = { id: 5, type: "PhotoFinishLoadPhotoFromFolder", widgets: [] };
  const graph = { id, setDirtyCanvas() {}, getNodeById: (id) => ({ 5: loader, 10: sampler })[id] ?? node };
  const node = {
    graph, id: 29, comfyClass: "PhotoFinishQAGate", inputs: [{ name: "image" }], widgets: [], properties: {},
    getInputLink(i) { return [{ origin_id: 10 }, { origin_id: 5 }][i] ?? null; },
    isInputConnected(i) { return i === 0; },
    addDOMWidget(name, type, root, opts) { return { root, value: opts.getValue }; },
  };
  if (review) node.inputs.push({ name: "review" });
  graph._nodes = [sampler, node];
  app.graph = graph;
  const { widget } = app.extension.getCustomWidgets().PHOTOFINISH_QA(node, "approval");
  const approve = widget.root.children.flatMap(c => c.children).find(b => b.textContent === "Approve & continue");
  const load = widget.root.children.flatMap(c => c.children).find(b => b.textContent?.startsWith("Load image"));
  const picker = widget.root.children.find(c => c.type === "file");
  const retry = widget.root.children.flatMap(c => c.children).find(b => b.textContent === "New seed & run");
  return { graph, approve, load, picker, retry, seed, root: widget.root, banner: () => widget.root.children[0].textContent, value: widget.value, close: () => node.onRemoved() };
}

for (const id of ["workflow", undefined]) {
  const other = panel(undefined);
  const gate = panel(id);
  try {
    // Repeated plain runs must update the originating panel only, even without a workflow ID.
    for (const key of ["first", "second"]) {
      api.submit = () => ({ prompt_id: key });
      await app.queuePrompt();
      history[key] = { prompt: [0, key, {}, {}] };
      result(key, key, "waiting");
      await tick();
      assert.match(gate.banner(), /Waiting/);
      assert.doesNotMatch(other.banner(), /Waiting/);
    }
    // A disconnect before history resolves rolls the widget back. The
    // abandoned replay must not submit those restored values.
    let submitted = 0;
    api.submit = () => ({ prompt_id: "unexpected-" + ++submitted });
    gate.approve.click();
    emit("reconnecting", {});
    await tick();
    assert.equal(submitted, 0);
    assert.equal(gate.value(), "");
    const queueNormally = app.queuePrompt;
    app.queuePrompt = async () => {
      emit("reconnecting", {}); // during graph serialization, before the API call
      await queueNormally();
    };
    gate.approve.click();
    await tick();
    app.queuePrompt = queueNormally;
    assert.equal(submitted, 0);
    assert.equal(gate.value(), "");
    api.submit = () => ({ prompt_id: "removed" });
    gate.approve.click();
    await tick();
    assert.equal(gate.value(), "second");
    emit("status", {});
    await tick();
    assert.equal(gate.value(), "");
    assert.equal(gate.approve.disabled, false);

    api.submit = () => ({ prompt_id: "late" });
    gate.approve.click();
    await tick();
    emit("reconnecting", {});
    assert.equal(gate.value(), "");
    result("first", "intervening", "waiting");
    await tick();
    assert.equal(gate.value(), "");
    result("late", "second", "approved");
    await tick();
    assert.match(gate.banner(), /^Approved/);
    assert.equal(gate.value(), "second");

    api.submit = () => ({ prompt_id: "third" });
    await app.queuePrompt();
    history.third = { prompt: [0, "third", {}, {}] };
    result("third", "third", "waiting");
    await tick();
    // Execution can finish before the HTTP submission reply identifies the prompt.
    api.submit = () => {
      result("unrelated", "other", "waiting");
      result("early", "third", "approved");
      emit("execution_success", { prompt_id: "early" });
      return { prompt_id: "early" };
    };
    gate.approve.click();
    await tick();
    assert.match(gate.banner(), /^Approved/);
    assert.equal(gate.value(), "third");

    history.early = { prompt: [0, "early", {}, {}] };
    result("early", "new", "waiting");
    await tick();
    api.submit = () => ({ prompt_id: "changed" });
    gate.approve.click();
    await tick();
    result("changed", "regenerated", "waiting");
    await tick();
    assert.match(gate.root.children.at(-2).textContent, /take changed/);

    history.changed = { prompt: [0, "changed", {}, {}] };
    api.submit = () => ({ prompt_id: "replacement" });
    gate.load.click();
    gate.picker.files = [{ name: "replacement.png" }];
    gate.picker.dispatchEvent(new Event("change"));
    await tick();
    const saved = gate.value();
    const { override } = JSON.parse(saved);
    assert.equal(override, "photofinish_qa/replacement.png");
    emit("reconnecting", {});
    assert.notEqual(gate.value(), saved);
    result("third", "intervening", "waiting");
    await tick();
    assert.notEqual(gate.value(), saved);
    const qa = [{ key: "loaded", state: "override", override, faces: [], report: [], result: { filename: override } }];
    emit("executed", { node: "29", prompt_id: "replacement", output: { qa } });
    await tick();
    assert.equal(gate.value(), saved);
    assert.equal(gate.root.children[8].style.display, "block");
    assert.match(gate.banner(), /Using the image/);

    history.replacement = { prompt: [0, "replacement", {}, {}] };
    api.submit = () => ({ prompt_id: "reseed" });
    gate.retry.click();
    await tick();
    const submittedSeed = gate.seed.value;
    assert.equal(gate.value().includes(override), false);
    emit("reconnecting", {});
    assert.equal(gate.value(), saved);
    assert.equal(gate.seed.value, 123);
    result("reseed", "new-take", "waiting");
    emit("execution_success", { prompt_id: "reseed" });
    await tick();
    assert.equal(gate.seed.value, submittedSeed);
    assert.equal(gate.root.children[8].style.display, "none");
    assert.match(gate.banner(), /Waiting/);
    history.reseed = { prompt: [0, "reseed", {}, {}] };
    api.submit = () => ({ prompt_id: "confirm" });
    gate.approve.click();
    await tick();
    assert.equal(gate.value(), "new-take");
    result("confirm", "new-take", "approved");
    await tick();

    // Disconnect with a replacement in the rollback state, then approve
    // another waiting result. Its confirmation supersedes that replacement.
    for (const outcome of ["waiting", "approved", "auto"]) {
      history.confirm = { prompt: [0, "confirm", {}, {}] };
      api.submit = () => ({ prompt_id: "load-again" });
      gate.load.click();
      gate.picker.dispatchEvent(new Event("change"));
      await tick();
      emit("executed", { node: "29", prompt_id: "load-again", output: { qa } });
      await tick();
      assert.equal(JSON.parse(gate.value()).override, override);
      history["load-again"] = { prompt: [0, "load-again", {}, {}] };
      api.submit = () => ({ prompt_id: "retry-again" });
      gate.retry.click();
      await tick();
      emit("reconnecting", {});
      result("third", "other", "waiting");
      await tick();
      api.submit = () => ({ prompt_id: "approve-other" });
      gate.approve.click();
      await tick();
      emit("reconnecting", {});
      if (outcome === "waiting") {
        history["approve-other"] = { prompt: [0, "approve-other", {}, {}] };
        result("approve-other", "changed", "waiting");
        await tick();
        assert.match(gate.root.children.at(-2).textContent, /take changed/);
        assert.match(gate.banner(), /Waiting/);
      } else {
        result("approve-other", "other", outcome);
        await tick();
        if (outcome === "approved") assert.equal(gate.value(), "other");
      }
      assert.equal(gate.value().includes(override), false);
      assert.equal(gate.root.children[8].style.display, "none");
    }
  } finally {
    gate.close();
    other.close();
  }
}

// A review decision rolled back by a disconnect during graph serialization
// must not reach the server. The next click still can.
{
  const gate = panel("reviews", true);
  const queueNormally = app.queuePrompt;
  try {
    api.submit = () => ({ prompt_id: "held" });
    await app.queuePrompt();
    const qa = [{ key: "held", state: "waiting", faces: [], report: [], review: { remaining: 2 }, result: { filename: "held" } }];
    emit("executed", { node: "29", prompt_id: "held", output: { qa } });
    await tick();
    assert.match(gate.banner(), /Reviewing/);
    let submitted = 0;
    api.submit = () => ({ prompt_id: "decision-" + ++submitted });
    app.queuePrompt = async () => {
      emit("reconnecting", {});
      await queueNormally();
    };
    gate.approve.click();
    await tick();
    assert.equal(submitted, 0);
    assert.match(gate.banner(), /Reviewing/);
    assert.equal(gate.approve.disabled, false);
    app.queuePrompt = queueNormally;
    gate.approve.click();
    await tick();
    assert.equal(submitted, 1);
  } finally {
    app.queuePrompt = queueNormally;
    gate.close();
  }
}
