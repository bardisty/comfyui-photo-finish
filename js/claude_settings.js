// Fibo Edit Prompt's Claude settings apply only when provider is claude.
// Hide them otherwise, so a local run doesn't look as if Claude were in use, and claude_megapixels isn't mistaken for
// the local model's size. Only the display changes: the inputs keep their place in the schema, and a hidden widget is
// still saved with the workflow and sent with the prompt, so workflows and API prompts saved before this load and run
// as they did. Spec-level advanced=True wouldn't do: the classic canvas has no advanced section and shows those rows.
//
// ComfyUI checks every active loader's file before a run, so choosing claude would still ask for the 7 GB vision model
// it doesn't use. Choosing it bypasses that loader, with a message, and choosing local again turns it back on. Only a
// choice made in the editor does this, never opening a workflow.
import { app } from "../../scripts/app.js";

const NODE = "PhotoFinishFiboEditPrompt";
const isClaude = (w) => w.name.startsWith("claude_");

const linked = (node, name) => {
  const slot = node.inputs?.findIndex((i) => i.widget?.name === name) ?? -1;
  return slot >= 0 && !!node.isInputConnected?.(slot);
};

function sync(node) {
  const provider = node.widgets?.find((w) => w.name === "provider");
  if (!provider) return;
  // a provider fed by a link could be either, so its settings stay in view
  const claude = provider.value === "claude" || linked(node, "provider");
  let changed = false;
  let shown = false;
  for (const w of node.widgets) {
    if (!isClaude(w)) continue;
    const hide = !claude && !linked(node, w.name); // a linked setting keeps its row, which anchors the link
    if (w._pfHidden === hide) continue;
    w._pfHidden = hide;
    w.hidden = hide;
    changed = true;
    shown ||= !hide;
  }
  if (!changed) return;
  // Rows that come back may need room. Hiding keeps the node's size: the text boxes take up the space.
  if (shown) node.expandToFitContent?.();
  node.setDirtyCanvas?.(true, true);
}

const ACTIVE = 0, BYPASSED = 4; // LiteGraph's node modes
const BY_US = "photo_finish_bypassed"; // on the loader, saved with the workflow: one you bypassed yourself stays so

const through = (node) => node?.type === "Reroute";

function clipLoader(node) {
  const seen = new Set();
  const from = (n, name) => n.getInputNode?.(n.inputs?.findIndex((i) => !name || i.name === name) ?? -1);
  let at = from(node, "clip");
  while (through(at) && !seen.has(at)) {
    seen.add(at);
    at = from(at);
  }
  // a node in between, such as a LoRA, isn't what asks for the file
  return !at || through(at) || at.inputs?.some((i) => i.link != null) ? null : at;
}

// everything the loader's outputs reach
function fedBy(node, seen = new Set()) {
  if (seen.has(node)) return [];
  seen.add(node);
  return (node.outputs ?? []).flatMap((_, slot) => node.getOutputNodes?.(slot) ?? [])
    .flatMap((n) => (through(n) ? fedBy(n, seen) : [n]));
}

function followProvider(node, provider) {
  const loader = clipLoader(node);
  if (!loader || linked(node, "provider")) return;
  const name = `"${loader.title || loader.type}"`;
  let detail;
  if (provider !== "claude") {
    if (!loader.properties?.[BY_US]) return;
    delete loader.properties[BY_US];
    if (loader.mode !== BYPASSED) return; // turned on by hand since
    loader.mode = ACTIVE;
    detail = `Turned ${name} back on for the local prompt.`;
  } else {
    // another node may still need the model
    const unused = (n) => n.type === NODE && !linked(n, "provider") && n.widgets?.find((w) => w.name === "provider")?.value === "claude";
    if (loader.mode !== ACTIVE || !fedBy(loader).every(unused)) return;
    loader.mode = BYPASSED;
    (loader.properties ??= {})[BY_US] = true;
    detail = `Bypassed ${name}. Claude writes the prompt, so its model isn't loaded or downloaded.`;
  }
  loader.setDirtyCanvas?.(true, true);
  app.extensionManager?.toast?.add({ severity: "info", summary: "Fibo Edit Prompt", detail, life: 8000 });
}

app.registerExtension({
  name: "PhotoFinish.ClaudeSettings",
  beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name !== NODE) return;
    const onConfigure = nodeType.prototype.onConfigure;
    nodeType.prototype.onConfigure = function () {
      const r = onConfigure?.apply(this, arguments);
      sync(this); // the saved provider is in place by now
      return r;
    };
    const onConnectionsChange = nodeType.prototype.onConnectionsChange;
    nodeType.prototype.onConnectionsChange = function () {
      const r = onConnectionsChange?.apply(this, arguments);
      sync(this);
      return r;
    };
  },
  nodeCreated(node) {
    if (node.comfyClass !== NODE) return;
    const provider = node.widgets?.find((w) => w.name === "provider");
    if (provider) {
      const callback = provider.callback;
      let last = provider.value;
      provider.callback = function () {
        const r = callback?.apply(this, arguments);
        sync(node);
        if (provider.value !== last) followProvider(node, provider.value);
        last = provider.value;
        return r;
      };
      const onConfigure = node.onConfigure;
      node.onConfigure = function () {
        const r = onConfigure?.apply(this, arguments);
        last = provider.value; // the saved one, which nobody chose just now
        return r;
      };
    }
    sync(node);
  },
});
