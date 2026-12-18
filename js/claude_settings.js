// Fibo Edit Prompt's Claude settings (model, effort, custom model ID and send size) apply only when provider is claude.
// Hide them otherwise, so a local run doesn't look as if Claude were in use, and claude_megapixels isn't mistaken for
// the local model's size. Only the display changes: the inputs keep their place in the schema, and a hidden widget is
// still saved with the workflow and sent with the prompt, so workflows and API prompts saved before this load and run
// as they did. Spec-level advanced=True wouldn't do: the classic canvas has no advanced section and shows those rows.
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
      provider.callback = function () {
        const r = callback?.apply(this, arguments);
        sync(node);
        return r;
      };
    }
    sync(node);
  },
});
