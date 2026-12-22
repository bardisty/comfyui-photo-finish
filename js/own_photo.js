// What an example needs when you load your own photo in place of its sample.
//
// 1. Output Names' photo_name follows the file in Load Image, so your results don't land in the sample's folder. It
//    changes only while it still matches the last file's name: a name you typed yourself is never touched, and neither
//    is an empty one (Output Names then makes a code from the picture).
// 2. The known facts, the web caption and the crop corners describe the sample. When the photo is another one and they
//    haven't changed, a message offers to clear them. Each example lists them in extra.photo_finish_sample_text:
//      {"nodeId": 11, "widget": "value", "label": "known facts", "text": "Studio portrait, 1903. ..."}
//    and its photos in extra.photo_finish_samples (js/samples.js).
import { app } from "../../scripts/app.js";

const SAMPLES = "photo_finish_samples";
const TEXTS = "photo_finish_sample_text";
const NAMES = "PhotoFinishOutputNames";
const SUFFIX = /^(-color-only|-bw)?$/; // what examples 08 and 09 add to the photo's name
const TITLE = "These still describe the sample photo";

const openGraph = () => app.rootGraph ?? app.graph;
const widgetOf = (node, name) => node?.widgets?.find((w) => w.name === name);

// The file a Load Image node holds. The mask editor saves a painted photo under a name of its own in clipspace/: it's
// the same photo, so that name says nothing.
function fileOf(node) {
  const value = widgetOf(node, "image")?.value;
  if (typeof value !== "string" || !value || value.startsWith("clipspace/")) return null;
  return value.replace(/\s*\[(input|output|temp)\]$/, "");
}

// photo_slug in photo_finish/delivery.py, for a file name without its folder and extension
function slug(file) {
  const name = file.split(/[\\/]/).pop().replace(/\.[^.]+$/, "");
  return name.trim().toLowerCase().normalize("NFKD").replace(/[^\x00-\x7f]/g, "")
    .replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 60);
}

// Load Image, up through the nodes that crop or pad its photo
function photoSource(node) {
  const seen = new Set();
  let at = node;
  while (at && !seen.has(at)) {
    seen.add(at);
    const slot = at.inputs?.findIndex((i) => i.name === "image" && !i.widget) ?? -1;
    if (slot < 0) return at === node ? null : at;
    at = at.getInputNode?.(slot);
  }
  return null;
}

const lastFile = new WeakMap(); // Output Names node -> the file its photo came from

function followName(node) {
  const file = fileOf(photoSource(node));
  if (!file) return;
  const before = lastFile.get(node);
  lastFile.set(node, file);
  const name = widgetOf(node, "photo_name");
  if (!before || before === file || typeof name?.value !== "string") return;
  const from = slug(before);
  if (!from || !name.value.startsWith(from) || !SUFFIX.test(name.value.slice(from.length))) return;
  const to = slug(file);
  name.value = to && to + name.value.slice(from.length); // no usable letters: empty, for a code from the picture
  name.callback?.(name.value);
  node.setDirtyCanvas?.(true, true);
}

function followNames(graph) {
  for (const node of graph?.nodes ?? []) if (node.type === NAMES) followName(node);
}

const listed = (graph, key) => (Array.isArray(graph.extra?.[key]) ? graph.extra[key] : []);

// the photos loaded in place of the samples, as one string, or "" while the samples are still there
function ownPhotos(graph) {
  return listed(graph, SAMPLES).filter((s) => s?.widget === "image")
    .map((s) => ({ file: fileOf(graph.getNodeById(s.nodeId)), sample: s.files?.[0]?.split("/").pop() }))
    .filter(({ file, sample }) => file && file !== sample).map(({ file }) => file).join("|");
}

// the sample's texts that nobody has changed
function sampleTexts(graph) {
  return listed(graph, TEXTS).filter((t) => t?.text && widgetOf(graph.getNodeById(t.nodeId), t.widget)?.value === t.text);
}

// back to what a new node starts with: empty for a text, the full frame for the corners
function clear(graph, texts) {
  graph.beforeChange?.();
  for (const { nodeId, widget, text } of texts) {
    const node = graph.getNodeById(nodeId);
    const w = widgetOf(node, widget);
    if (w?.value !== text) continue; // edited since the message appeared
    const input = node.constructor?.nodeData?.input;
    const start = (input?.required?.[widget] ?? input?.optional?.[widget])?.[1]?.default;
    w.value = typeof start === "string" ? start : "";
    w.callback?.(w.value);
  }
  graph.afterChange?.();
  graph.setDirtyCanvas?.(true, true);
}

let message = null; // the one on screen: {id, graph, own}
const answered = new WeakMap(); // graph -> the photo whose message was closed or acted on

// Closed with its ×: leave that photo's texts alone. The frontend doesn't report a close, and its messages can also be
// off screen for a while with nobody closing them.
document.addEventListener("click", ({ target }) => {
  if (!message || !target.closest?.('[data-testid="toast-close"]')) return;
  if (!target.closest('[data-testid="toast"]')?.textContent.includes(TITLE)) return;
  answered.set(message.graph, message.own);
  message = null;
}, true);

function hideMessage() {
  app.extensionManager?.toast?.dismiss?.(message.id);
  message = null;
}

function offerToClear(graph) {
  const own = ownPhotos(graph);
  const texts = own ? sampleTexts(graph) : [];
  // the texts were changed, another photo was loaded or another tab opened; the tab's message comes back with it
  if (message && (message.graph !== graph || message.own !== own || !texts.length)) hideMessage();
  if (!own) answered.delete(graph); // back to the sample, by hand or with undo
  if (!texts.length || message || answered.get(graph) === own) return;
  const toast = app.extensionManager?.toast;
  const labels = texts.map((t) => t.label).join(", ");
  const description = labels[0].toUpperCase() + labels.slice(1) + ".";
  if (typeof toast?.info !== "function") { // an older frontend, without buttons on its messages
    answered.set(graph, own);
    toast?.add?.({ severity: "warn", summary: TITLE, detail: `${description} Change them before you run.`, life: 15000 });
    return;
  }
  const id = toast.info(TITLE, { description, action: { label: "Clear them", onClick: () => {
    answered.set(graph, own);
    if (message?.id === id) hideMessage();
    clear(graph, texts);
  } } });
  message = { id, graph, own };
}

function check() {
  const graph = openGraph();
  if (!graph) return;
  followNames(graph);
  offerToClear(graph);
}

app.registerExtension({
  name: "PhotoFinish.OwnPhoto",
  // Polling sees every way a photo can change: the picker, an upload, a paste, undo, the Parameters panel.
  setup() {
    setInterval(check, 1000);
  },
  afterConfigureGraph() {
    followNames(openGraph()); // the file to compare with, before anyone can pick another
  },
  nodeCreated(node) {
    if (node.comfyClass !== NAMES) return;
    const name = widgetOf(node, "photo_name");
    if (!name) return;
    // Run can come less than a second after the photo. The frontend calls this just before it reads the values.
    const beforeQueued = name.beforeQueued;
    name.beforeQueued = function () {
      followName(node);
      return beforeQueued?.apply(this, arguments);
    };
  },
});
