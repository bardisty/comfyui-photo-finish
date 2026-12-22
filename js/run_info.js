// The report box is added when a node is created, four lines tall, so a node never changes size when it runs or loads.
// The node remembers it has the box (a property saved with the workflow), so nodes saved before the box existed load
// at their old size, without it. The box's text is never saved; a cached run re-sends it. Adapted from MiniMax H3
// Pro's web/run_info.js.
import { api } from "../../scripts/api.js";
import { app } from "../../scripts/app.js";

const PREFIX = "PhotoFinish";
const SKIP = new Set(["PhotoFinishQAGate", "PhotoFinishQAVideoGate", "PhotoFinishRunIf"]); // the gates have a panel
// Nodes that show an image get no box: in Nodes 2.0 a text box beside an image preview makes the node grow. Perspective
// Correct shows its report in its editor, and Face Identity Check draws its summary onto the annotated image.
const WITH_IMAGE = new Set(["PhotoFinishPerspectiveCorrect", "PhotoFinishFaceIdentityCheck"]);
const LINE = 15;
const BOX = 4 * LINE + 28; // four lines of 10 px monospace text, plus the box's padding and margin
const MAX = 16 * LINE + 28;
const TALL = new Set(["PhotoFinishBatchStatus"]); // the report is the whole node: one line per scan, so no height limit
const FLAG = "photofinish_report_box";
// fresh nodes big enough to use: Face Identity Check's photo (and the summary on it) readable, Fibo Edit Prompt's
// text boxes more than a line each
const MIN_SIZE = { PhotoFinishBatchStatus: [480, 420], PhotoFinishFaceIdentityCheck: [400, 560], PhotoFinishFiboEditPrompt: [420, 820],
                   PhotoFinishDescribeSceneColors: [420, 640] };
const PLACEHOLDER = "The report appears here after a run.";

function textOf(output) {
  const text = output?.text;
  if (text == null) return "";
  return Array.isArray(text) ? text.filter((t) => t != null).join("\n\n") : String(text);
}

const boxOf = (node) => node.widgets?.find((w) => w.name === "preview_text");
const previews = () => window.comfyAPI?.textPreviewWidgets;

// the box's text area, in either renderer
function areaOf(node) {
  const el = boxOf(node)?.element;
  return (el?.tagName === "TEXTAREA" ? el : el?.querySelector?.("textarea"))
    ?? document.querySelector(`[data-node-id="${node.id}"] .widget-text-preview textarea`);
}

function markOverflow(node, tries = 0) {
  const area = areaOf(node);
  if (!area) {
    if (tries < 30) requestAnimationFrame(() => markOverflow(node, tries + 1));
    return;
  }
  const more = area.scrollHeight > area.clientHeight + 1;
  area.style.overflowY = more ? "scroll" : "auto";
  area.style.scrollbarColor = more ? "var(--descrip-text, #999) transparent" : "";
}

// Frontend 1.59 has updateTextPreviewWidgets; 1.61 dropped it, and the box's own value setter does the same job there.
function setText(node, text) {
  const api = previews();
  if (api?.updateTextPreviewWidgets) api.updateTextPreviewWidgets(node, { text: [text] });
  else {
    const box = boxOf(node);
    if (box) box.value = text;
  }
}

function addBox(node, nodeType) {
  const api = previews();
  if (!api?.addTextPreviewWidgets || boxOf(node)) return;
  const size = [...node.size];
  api.addTextPreviewWidgets(node);
  const mode = node.widgets.find((w) => w.name === "preview_mode");
  if (mode) mode.hidden = true; // a report has no use for the Plain text / Markdown switch
  const box = boxOf(node);
  if (box?.options) {
    box.options.getMinHeight = () => BOX;
    if (!TALL.has(node.type)) box.options.getMaxHeight = () => MAX;
  }
  node.properties ??= {};
  node.properties[FLAG] = true;
  // the frontend still holds the last run's output after a tab switch or a reload of the same workflow
  const last = textOf(app.nodeOutputs?.[String(node.id)]);
  try { setText(node, last || PLACEHOLDER); } catch (err) { console.warn("[PhotoFinish] report box:", err); }
  const min = node.computeSize();
  const vue = !!app.extensionManager?.setting?.get?.("Comfy.VueNodes.Enabled");
  node.setSize([Math.max(size[0], min[0]), vue ? size[1] : Math.max(size[1], min[1])]);
  markOverflow(node);
}

function showText(node, output) {
  const text = textOf(output);
  const api = previews();
  if (!text || !boxOf(node) || !api) return;
  setText(node, text);
  requestAnimationFrame(() => markOverflow(node));
}

// A standalone Batch Status can finish before the queue reply, when the editor doesn't yet know
// which tab should get onExecuted. Only use a result explicitly addressed to this workflow.
api.addEventListener("executed", ({ detail }) => {
  const graph = app.rootGraph ?? app.graph;
  if (!detail?.workflow_id || detail.workflow_id !== graph?.id) return;
  const node = graph.getNodeById(detail.display_node ?? detail.node);
  if (node?.type === "PhotoFinishBatchStatus" && boxOf(node)?.value !== textOf(detail.output)) {
    showText(node, detail.output);
  }
});

// ComfyUI's own message for a failed node says only that it "threw an error during execution", and keeps the reason
// behind View details. Show the reason on the node: in its report box, or where its panel puts it (onFailure). A run
// stops at the first node that fails, so a workflow has at most one.
const failures = new Map(); // workflow id -> the failure to show once that workflow's tab is open
const shown = new Map(); // workflow id -> the node that shows one, until the next run starts
const panels = new WeakMap();

/** show(reason) puts a node's failure on its panel, and show(null) takes it off. */
export function onFailure(node, show) {
  panels.set(node, show);
}

// the server names a node inside a subgraph by its path, "12:2"
function nodeAt(path) {
  let graph = app.rootGraph ?? app.graph;
  let node = null;
  for (const id of path.split(":")) {
    node = graph?.getNodeById?.(id);
    graph = node?.subgraph;
  }
  return node?.type?.startsWith(PREFIX) ? node : null;
}

function showFailure() {
  const workflow = (app.rootGraph ?? app.graph)?.id;
  const failure = failures.get(workflow);
  const node = failure && nodeAt(failure.node);
  if (!node) return;
  failures.delete(workflow);
  shown.set(workflow, node);
  if (panels.has(node)) panels.get(node)(failure.reason);
  else if (boxOf(node)) {
    setText(node, `This node failed.\n${failure.reason}`);
    requestAnimationFrame(() => markOverflow(node));
  } else {
    app.extensionManager?.toast?.add({ severity: "error", summary: `${node.title || node.type} failed`, detail: failure.reason });
  }
}

api.addEventListener("execution_error", ({ detail }) => {
  const reason = String(detail?.exception_message ?? "").trim();
  if (!reason || detail.node_id == null || !detail.node_type?.startsWith(PREFIX)) return;
  failures.set(detail.workflow_id || (app.rootGraph ?? app.graph)?.id, { node: String(detail.node_id), reason });
  setTimeout(showFailure, 0); // after QA Gate has put its panel back
});

api.addEventListener("execution_start", ({ detail }) => {
  const workflow = detail?.workflow_id || (app.rootGraph ?? app.graph)?.id;
  const node = shown.get(workflow);
  failures.delete(workflow);
  shown.delete(workflow);
  if (!node) return;
  if (panels.has(node)) panels.get(node)(null);
  else if (boxOf(node)) setText(node, PLACEHOLDER);
});

// Nodes 2.0 lays the box out itself and would give it a tall node's spare height. Mark each Photo Finish node that
// has a box whenever Nodes 2.0 mounts it (on load, or when the renderer is switched on later), and pin the box and its
// wrapper with a stylesheet rule, which outlasts Vue re-rendering the node. The classic canvas uses getMinHeight above.
const style = document.createElement("style");
style.textContent = `
[data-pf-report] .widget-text-preview { min-height: ${BOX}px !important; }
[data-pf-report] .widget-text-preview textarea { min-height: ${BOX - 12}px !important; height: 100% !important; overflow-y: auto; }`;
document.head.append(style);

let pending = false;
function markHosts() {
  pending = false;
  for (const host of document.querySelectorAll("[data-node-id]:not([data-pf-report])")) {
    const node = app.graph?.getNodeById?.(host.dataset.nodeId);
    if (!node?.properties?.[FLAG] || !boxOf(node)) continue;
    host.dataset.pfReport = "1";
    const area = host.querySelector(".widget-text-preview textarea");
    // the wheel scrolls a report that overflows, instead of zooming the canvas under it
    area?.addEventListener("wheel", (e) => { if (area.scrollHeight > area.clientHeight) e.stopPropagation(); }, { passive: true });
  }
}
new MutationObserver(() => {
  if (!pending) { pending = true; requestAnimationFrame(markHosts); }
}).observe(document.body, { childList: true, subtree: true });

// The classic canvas shows no tooltip over a multiline text box, so give each of the node's own text boxes its
// tooltip as a hover title. Only widgets that are a text box themselves: a panel (QA Gate's) has its own titles.
function titleTextBoxes(node, nodeData) {
  const specs = { ...(nodeData.input?.required ?? {}), ...(nodeData.input?.optional ?? {}) };
  for (const w of node.widgets ?? []) {
    const tip = specs[w.name]?.[1]?.tooltip;
    const area = w.element?.tagName === "TEXTAREA" ? w.element : w.inputEl?.tagName === "TEXTAREA" ? w.inputEl : null;
    if (tip && area && !area.title) area.title = tip;
  }
}

app.registerExtension({
  name: "PhotoFinish.RunInfo",
  setup() {
    // a run can fail while another workflow's tab is open
    app.canvas?.canvas?.addEventListener("litegraph:set-graph", () => requestAnimationFrame(showFailure));
  },
  // A workflow opened afresh is a new copy, which the earlier copy's failure doesn't belong on.
  afterConfigureGraph() {
    const workflow = (app.rootGraph ?? app.graph)?.id;
    failures.delete(workflow);
    shown.delete(workflow);
  },
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (!nodeData.name.startsWith(PREFIX)) return;
    const reports = !SKIP.has(nodeData.name) && !WITH_IMAGE.has(nodeData.name)
      && ((nodeData.output_name ?? []).includes("report") || nodeData.name === "PhotoFinishOutputNames");
    const onNodeCreated = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () {
      const r = onNodeCreated?.apply(this, arguments);
      // a node loaded from a workflow is configured right after it's created: wait to see whether it had the box
      setTimeout(() => {
        // the heights are for the classic canvas, which shows advanced inputs; Nodes 2.0 folds them away and sizes itself
        const min = MIN_SIZE[nodeData.name];
        const vue = !!app.extensionManager?.setting?.get?.("Comfy.VueNodes.Enabled");
        const folds = vue && !["PhotoFinishFaceIdentityCheck", "PhotoFinishBatchStatus"].includes(nodeData.name);
        if (min && !this._pfConfigured) this.setSize([Math.max(this.size[0], min[0]), folds ? this.size[1] : Math.max(this.size[1], min[1])]);
        if (reports && (!this._pfConfigured || this.properties?.[FLAG])) addBox(this, nodeData.name);
        titleTextBoxes(this, nodeData);
      }, 0);
      return r;
    };
    const onConfigure = nodeType.prototype.onConfigure;
    nodeType.prototype.onConfigure = function () {
      this._pfConfigured = true;
      return onConfigure?.apply(this, arguments);
    };
    if (!reports) return;
    const onExecuted = nodeType.prototype.onExecuted;
    nodeType.prototype.onExecuted = function (output) {
      onExecuted?.apply(this, arguments);
      showText(this, output);
    };
  },
});
