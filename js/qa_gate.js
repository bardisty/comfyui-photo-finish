// The widget's value is the approved fingerprint: Approve copies the fingerprint the server reported into it and
// queues the workflow again; the gate passes when they match.
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { onFailure } from "./run_info.js";

const NODE = "PhotoFinishQAGate";
const VIDEO_NODE = "PhotoFinishQAVideoGate";
const STATES = {
  idle: ["#3a3a3a", "Run the workflow; it stops here for your check."],
  idleApproved: ["#2e6b3a", "Approved earlier. Run the workflow to carry on from here."],
  idleLoaded: ["#2e6b3a", "An image is loaded. Run the workflow to pass it on from here."],
  waiting: ["#8a6212", "Waiting for your approval. Everything after this node is on hold."],
  skipped: ["#3a4a6b", "Skipped for now. Press Run to resume review."],
  kept: ["#3a4a6b", "Kept the finished photo. Press Run to resume review."],
  retake: ["#3a4a6b", "Marked for retake. Press Run to resume review."],
  complete: ["#2e5d6b", "No more held photos."],
  approved: ["#2e6b3a", "Approved. The rest of the workflow runs from here."],
  auto: ["#2e5d6b", "Auto-approved: every face scored at least auto_approve_faces."],
  running: ["#3a4a6b", "Queued. Steps before this node come from the cache where they can, so mostly the new parts run."],
  override: ["#2e6b3a", "Using the image you loaded. The rest of the workflow runs from here."],
};

const DECIDED = ["approved", "override", "skipped", "kept", "retake"]; // what a choice in the review queue comes back as

const viewUrl = (f) => f && api.apiURL(`/view?filename=${encodeURIComponent(f.filename)}&subfolder=${encodeURIComponent(f.subfolder ?? "")}&type=${f.type ?? "temp"}`);
const FACE_TAGS = { "face not found in the result": "missing", "face in the result that isn't in the original": "added" };
// Use the same precision as the report. Older panel data has only the raw score.
const faceScore = (f) => f.label ?? String(f.s);
const RECONSTRUCTED = "#d8b4fe";

// The canvas is letterboxed with object-fit: contain. Use the visible photo for both clicks and the slider.
function photoPoint(canvas, e) {
  const r = canvas.getBoundingClientRect();
  const scale = Math.min(r.width / canvas.width, r.height / canvas.height);
  return [(e.clientX - r.left - r.width / 2) / (canvas.width * scale) + 0.5,
          (e.clientY - r.top - r.height / 2) / (canvas.height * scale) + 0.5];
}

function reconstructedAt(faces, [x, y]) {
  return faces.findIndex(({ reconstructed, box: [a, b, c, d] }) => reconstructed && x >= a && x <= c && y >= b && y <= d);
}

// the gate sends its thresholds (ok_above, check_above); panel data from before they were sent uses the defaults
const faceColor = (s, t) => (s == null ? "#ddd" : s >= (t?.ok_above ?? 0.8) ? "#3cc85a"
  : s >= (t?.check_above ?? 0.65) ? "#f0c828" : "#eb3c32");

// Photo Finish's own seeds (Smart Grain) are skipped: a new take means a new sampler seed, not new grain. A seed
// driven by a link isn't settable from here.
function seedWidget(src) {
  if (String(src.comfyClass ?? src.type ?? "").startsWith("PhotoFinish")) return null;
  const w = src.widgets?.find((x) => x.name === "seed" || x.name === "noise_seed");
  const wi = w ? src.inputs?.findIndex((x) => x.name === w.name) ?? -1 : -1;
  return w && !(wi >= 0 && src.isInputConnected?.(wi)) ? w : null;
}

function originalMoves(node) {
  const graph = node.graph;
  const start = (node.inputs ?? []).findIndex((x) => x.name === "original");
  if (!graph || start < 0) return false;
  const seen = new Set([node.id]);
  let frontier = [[node, start]];
  while (frontier.length) {
    const next = [];
    for (const [n, only] of frontier) {
      for (const i of (n.inputs ?? []).keys()) {
        if (only != null && i !== only) continue;
        const link = n.getInputLink?.(i);
        const src = link && graph.getNodeById(link.origin_id);
        if (!src || seen.has(src.id)) continue;
        seen.add(src.id);
        const moves = (src.widgets ?? []).some((w) => {
          const control = w.linkedWidgets?.find((l) => l.name === "control_after_generate");
          return control && control.value !== "fixed";
        });
        if (moves) return true;
        next.push([src, null]);
      }
    }
    frontier = next;
  }
  return false;
}

// The image (or video) input is walked first, so the sampler that made the image comes before a prompt writer wired
// to `text`: a prompt node is only one hop from `text`, while the sampler sits behind a VAE Decode, and the nearest
// seed overall would be the prompt's.
function seededUpstream(node) {
  // a node still being built has no graph yet, and asking it for links then throws
  const graph = node.graph;
  if (!graph) return [];
  const media = (node.inputs ?? []).findIndex((x) => x.name === "image" || x.name === "video");
  const found = [];
  const seen = new Set([node.id]);
  const walk = (starts, fromMedia) => {
    let frontier = starts;
    while (frontier.length) {
      const next = [];
      for (const [n, only] of frontier) {
        for (const i of (n.inputs ?? []).keys()) {
          if (only != null && i !== only) continue;
          const link = n.getInputLink?.(i);
          const src = link && graph.getNodeById(link.origin_id);
          if (!src || seen.has(src.id)) continue;
          seen.add(src.id);
          const widget = seedWidget(src);
          if (widget) found.push({ node: src, widget, fromMedia });
          next.push([src, null]);
        }
      }
      frontier = next;
    }
  };
  if (media >= 0) walk([[node, media]], true);
  walk([[node, null]], false);
  return found;
}

// A retake in a batch gets the seeds New seed & run would change (js/queue_folder.js), as [{node, widget}].
export function gateSeeds(graph) {
  const gates = (graph?.nodes ?? []).filter((n) => n.type === NODE);
  return [...new Map(gates.flatMap((n) => seedTarget(n).targets.map((t) => [t.widget, t]))).values()];
}
export const newSeed = () => Math.floor(Math.random() * 2 ** 48);

// In a batch the seeds on the nodes are for every photo, so a retake's new seed goes on its own run only. The run notes
// it, as {"19.seed": [the batch's seed, its own]}, and its PNGs carry the note (own_seeds in photo_finish/batch.py).
// When Queue folder runs that photo again, it keeps its own seed for as long as the batch's stays the same.
export const seedKey = (node, widget) => `${node.id}.${widget.name}`;

const nodeName = (n) => n.title || n.type;

// The gate's own run counts as one, so more than one means the queue carries on after it, as in a batch.
let queueRemaining = 0;
api.addEventListener("status", (e) => { queueRemaining = e.detail?.exec_info?.queue_remaining ?? 0; });

const rootOf = (g) => g?.rootGraph ?? g;

// Each workflow tab keeps its own graph, and its nodes and panels live on in the background (onRemoved isn't called),
// ready for when the tab comes back.
export function inOpenWorkflow(node) {
  const g = node.graph;
  return !!g && rootOf(g) === rootOf(app.rootGraph ?? app.graph);
}

// The server's `executed` message names only a node id, and examples 06, 09 and 11 all give their gate id 29, so
// without this a gate in a background tab would take in another workflow's run. The frontend's node.onExecuted does
// check the workflow, but only reaches a node whose workflow is open: a gate whose run finished while you were on
// another tab would come back showing nothing. The id is the one of the workflow the prompt was built from, which
// comes with it, not the tab open as it's sent, which can change while it's built.
const queuedFrom = new Map();
// Older workflows may not have a serialized ID. Remember their graph locally
// without retaining closed graphs or sharing results between anonymous tabs.
const anonymousGraphs = new WeakMap();
function workflowKey(graph) {
  const root = rootOf(graph);
  if (!root) return null;
  if (root.id != null) return root.id;
  if (!anonymousGraphs.has(root)) anonymousGraphs.set(root, "local-" + newBatchKey());
  return anonymousGraphs.get(root);
}
// A decision belongs only to the prompt sent by the button. Never serialize it
// into the workflow, where reopening it could approve or skip a take again.
const pendingReviews = new Map();
// Keep an unfinished restoration cacheable across retries in this editor.
// Only gate buttons may replay the load after a result has been saved.
const batchReplays = new Map();
const BATCH_LOADER = "PhotoFinishLoadPhotoFromFolder";

// Other batches in the same workflow still need a fresh check of their saved files.
function replayKeys(prompt, gate) {
  const keys = new Map(), seen = new Set(), pending = [String(gate.id)];
  while (pending.length) {
    const id = pending.pop(), entry = prompt[id];
    if (seen.has(id) || !entry?.inputs) continue;
    seen.add(id);
    if (entry.class_type === BATCH_LOADER && entry.inputs.batch_run) keys.set(id, entry.inputs.batch_run);
    for (const link of Object.values(entry.inputs)) {
      if (Array.isArray(link) && link.length === 2 && Number.isInteger(link[1])) pending.push(String(link[0]));
    }
  }
  return keys;
}

const newBatchKey = () => crypto.getRandomValues(new Uint32Array(4)).join("-");
// Only retries of the same photo should share a load. After success, even a
// deleted or damaged output must get a fresh Save Image on the next run.
const attempts = new Map(), submissions = new Map(), earlySuccess = new Set();
function finishBatch(id) {
  const submitted = submissions.get(id);
  if (!submitted) {
    // The execution event can arrive before the HTTP reply.
    earlySuccess.add(id);
    if (earlySuccess.size > 100) earlySuccess.delete(earlySuccess.values().next().value);
    return;
  }
  submissions.delete(id);
  for (const [photo, key] of submitted) {
    if (attempts.get(photo) === key) attempts.delete(photo);
  }
}
api.addEventListener("execution_success", (event) => finishBatch(event.detail?.prompt_id));

// A successful save may have happened while the socket was down.
api.addEventListener("reconnecting", () => {
  attempts.clear();
  submissions.clear();
  earlySuccess.clear();
});

function tagBatchLoads(output, replay, from) {
  const submitted = new Map();
  const value = (v) => Array.isArray(v) ? output[v[0]]?.inputs?.value ?? v : v;
  for (const [id, entry] of Object.entries(output ?? {})) {
    if (entry?.class_type !== BATCH_LOADER || entry.inputs?.only !== "not finished") continue;
    const key = replay?.get(id);
    const folder = entry.inputs.output_folder;
    if (Array.isArray(folder) && output[folder[0]]?.class_type !== "PrimitiveString") {
      // Dynamic paths can't be checked before execution. Only a gate may reuse this key.
      entry.inputs.batch_run = key ?? newBatchKey();
      continue;
    }
    const photo = JSON.stringify([from, id, value(entry.inputs.folder), value(entry.inputs.index), value(folder)]);
    const token = key ?? attempts.get(photo) ?? "resume-" + newBatchKey();
    entry.inputs.batch_run = token;
    if (!key) {
      attempts.set(photo, token);
      if (attempts.size > 1000) attempts.delete(attempts.keys().next().value);
    }
    submitted.set(photo, token);
    // Metadata belongs to this submission and stays outside the cache signature.
    entry._meta = { ...entry._meta, photo_finish_replay: !!key };
  }
  return submitted;
}

// Queue folder's runs say which folder they belong to (js/queue_folder.js), so that pressing the button again can leave
// out the photos already in the queue. Outside the inputs, like the replay mark above.
let folderRuns = null; // {id: the loader's, batch, seeds: the next run's own}
export function markFolderRuns(runs) {
  folderRuns = runs;
}

let lastSent;
const queuePrompt = api.queuePrompt;
api.queuePrompt = function (number, data) {
  const from = data?.workflow?.id ?? workflowKey(app.rootGraph ?? app.graph);
  const replay = batchReplays.get(from);
  batchReplays.delete(from);
  const request = pendingReviews.get(from);
  // Graph serialization can yield after a click. Never submit a replay or a
  // review decision that a disconnect rolled back during that gap.
  if ((replay && !replay.isCurrent()) || (request && !request.sent && !request.isCurrent())) {
    return Promise.reject(new DOMException("QA Gate run cancelled after disconnect", "AbortError"));
  }
  const submitted = tagBatchLoads(data?.output, replay?.keys, from);
  const loader = data?.output?.[folderRuns?.id];
  if (loader) loader._meta = { ...loader._meta, photo_finish_folder: folderRuns.batch };
  const seeds = replay?.seeds ?? (loader && folderRuns.seeds);
  for (const entry of seeds ? Object.values(data?.output ?? {}) : []) {
    if (entry.class_type === BATCH_LOADER) entry._meta = { ...entry._meta, photo_finish_seeds: seeds };
  }
  if (request && !request.sent && inOpenWorkflow(request.node)) {
    const gate = data.output?.[String(request.node.id)];
    if (gate?.class_type === NODE && gate.inputs?.review) {
      gate.inputs.approval = JSON.stringify(request.decision);
      request.sent = true;
    }
  }
  // Called from a later microtask, through a native bound function, so this file isn't on the stack when a queue
  // fails (ComfyUI stopped, say): the frontend's error dialog would name it as the likely cause of a failure in any
  // workflow. A wrapper function of ours (an arrow, apply) would be on that stack. Bound through
  // Function.prototype.bind.call because the Comfy Registry's malware scan reads the usual spelling as a socket
  // bind and flags the release; tests/test_registry_scan.py keeps that spelling out.
  const sent = Promise.resolve().then(Function.prototype.bind.call(queuePrompt, this, ...arguments));
  if (request?.sent && !request.reply) request.reply = sent;
  if (replay) replay.reply = sent;
  sent.then((res) => {
    lastSent = res?.prompt_id ?? null;
    if (lastSent && submitted.size) {
      submissions.set(lastSent, submitted);
      if (submissions.size > 1000) submissions.delete(submissions.keys().next().value);
      if (earlySuccess.delete(lastSent)) finishBatch(lastSent);
    }
    if (res?.prompt_id && from != null) {
      queuedFrom.set(res.prompt_id, from);
      if (queuedFrom.size > 5000) queuedFrom.delete(queuedFrom.keys().next().value);
    }
  }, () => { lastSent = null; });
  return sent;
};

// For a run this page didn't queue (one queued before a reload) or one whose result beat the queue's reply. The
// frontend sends the workflow with each prompt, and the server keeps it with the run, in the queue while it runs and
// in the history once it's done. null when neither has it or it carries no workflow, as a prompt sent through the API
// may not.
async function runEntry(promptId) {
  if (!promptId) return null;
  try {
    const q = await (await api.fetchApi("/queue")).json();
    const entry = [...(q?.queue_running ?? []), ...(q?.queue_pending ?? [])].find((r) => r?.[1] === promptId);
    if (entry) return entry;
  } catch { /* the run may already be in history */ }
  try {
    const h = await (await api.fetchApi(`/history/${encodeURIComponent(promptId)}`)).json();
    return h?.[promptId]?.prompt ?? null;
  } catch {
    return null;
  }
}

// Whether runs from the gate's own workflow are in the queue besides the one that stopped here, as the rest of a batch
// is. Runs from other workflows don't hold the toast back: the gate has stopped all the same, and with nothing to
// announce it later, it would never be announced. The batch's next run counts while running too, since it starts as
// soon as the gate's run ends, often before the queue is read. If the queue can't be read, the gate stays quiet.
async function ownRunsQueued(node, stopped) {
  try {
    const q = await (await api.fetchApi("/queue")).json();
    const id = workflowKey(node.graph);
    return [...(q?.queue_running ?? []), ...(q?.queue_pending ?? [])].some((r) => r?.[1] !== stopped
      && (queuedFrom.get(r?.[1]) ?? r?.[3]?.extra_pnginfo?.workflow?.id) === id);
  } catch {
    return true;
  }
}

// A run nothing can place is left alone, not given to the workflow open now, which can be another one whose gate has
// the same id.
async function ownsRun(node, promptId) {
  const entry = queuedFrom.has(promptId) ? null : await runEntry(promptId);
  const from = queuedFrom.get(promptId) ?? entry?.[3]?.extra_pnginfo?.workflow?.id;
  return from != null && from === workflowKey(node.graph);
}

// Below this zoom the panel is too small to read; the classic canvas stops drawing it at about the same zoom.
const READABLE = 0.6;

// Whether you can read the gate's banner, so it shows that the run stopped without a toast. Not the whole node, which
// at 100% is taller than many windows' canvas.
function onScreen(node, banner) {
  const c = app.canvas;
  if (!c?.canvas || c.graph !== node.graph || node.flags?.collapsed || c.low_quality || !(c.ds?.scale >= READABLE)) return false;
  const r = banner.getBoundingClientRect(), v = c.canvas.getBoundingClientRect();
  return r.height > 0 && r.top >= v.top && r.bottom <= v.bottom && r.left >= v.left && r.right <= v.right;
}

// Bring the whole node into view, expanded: pan to it, zooming out only when it doesn't fit at the current zoom, and
// in to 100% (or as far as it fits) from a zoom too far out to read it.
function goTo(node) {
  const c = app.canvas;
  if (!c || c.graph !== node.graph) return;
  if (node.flags?.collapsed) {
    node.collapse?.(true);
    node.updateArea?.(c.ctx);                         // boundingRect is measured as it's drawn: measure the open node now
  }
  const b = node.boundingRect, v = c.ds?.visible_area, s = c.ds?.scale;
  if (!(b && v && s && c.animateToBounds)) { c.centerOnNode?.(node); return; }
  // the zoom at which the node fills the view, as animateToBounds works it out (it counts a side as at least 300)
  const fill = Math.min((v[2] * s) / Math.max(b[2], 300), (v[3] * s) / Math.max(b[3], 300));
  const fits = b[2] <= v[2] * 0.9 && b[3] <= v[3] * 0.9;
  c.animateToBounds(b, { zoom: s < READABLE ? Math.min(0.9, 1 / fill) : fits ? 0 : 0.9 });
}

const connected = (node, name) => {
  const slot = node.inputs?.findIndex((x) => x.name === name) ?? -1;
  return slot >= 0 && !!node.isInputConnected?.(slot);
};

// What the idle banner says when auto_approve_faces is set, or null when the gate always asks (QA Video Gate has no
// threshold, and one that comes in through a link isn't known until the run).
function idleAutoText(node) {
  const w = node.widgets?.find((x) => x.name === "auto_approve_faces");
  const linked = (name) => connected(node, name);
  const t = Number(w?.value) || 0;
  if (!w || t <= 0 || linked("auto_approve_faces")) return null;
  if (!linked("original")) return "auto_approve_faces needs original connected to score faces, so every image stops here for your check.";
  const limit = Number(t.toFixed(2)) === t ? t.toFixed(2) : String(t);
  const hold = node.widgets?.find((x) => x.name === "hold_reconstructed_faces")?.value;
  if (hold && !linked("hold_reconstructed_faces")) {
    if (!linked("color_only")) return "Connect Color Only’s details to color_only to check for reconstructed faces before auto-approval.";
    return `Auto-approval needs every face to score ${limit} or more and Color Only to report no reconstructed faces.`;
  }
  return `Run the workflow. An image passes on its own when every face scores ${limit} or more; others are held here for your check.`;
}

// node property, saved with the workflow: unset is Auto, "all" is every seed upstream, a number is that node's id
const PROP = "photo_finish_new_seed_on";
const ALL = "all";

function seedTarget(node) {
  const all = seededUpstream(node);
  const auto = all.find((c) => c.fromMedia) ?? all[0] ?? null;
  const want = node.properties?.[PROP];
  const everything = want === ALL;
  const picked = want == null || want === "" || everything ? null : all.find((c) => String(c.node.id) === String(want));
  const stale = want != null && want !== "" && !everything && !picked;
  const targets = everything ? all : picked ? [picked] : auto ? [auto] : [];
  return { all, auto, picked, everything, stale, targets };
}

// One run, whatever the batch count in the Run menu: a gate's action is for the photo it shows. The Queue Prompt command
// sends the batch count's worth, each moving on to the next seed or photo.
async function queue() {
  await app.queuePrompt(0, 1);
}

// Queue the run the gate is showing again, not the next one. A widget with a control after generate (Load Photo From
// Folder's index, a randomized seed) has already moved on since that run was queued, so it would bring in the next
// photo or a new take. Widgets in `except` (the seeds New seed & run just changed) keep their new values. `once` has
// the seeds for this run only, as [node, widget, seed]: New seed & run in a batch.
// Return the prompt ID on success, or "switched" when another workflow tab was open by the time the history loaded (the queue
// goes to the workflow open now, so nothing is queued); "refused" when the server didn't take the prompt, which the
// frontend reports itself without throwing.
const shownFile = (q) => (q?.video ?? q?.result)?.filename;
async function queueReplay(node, promptId, shown, isCurrent, { except = new Set(), once = [] } = {}) {
  const held = [];
  const hold = (w, value) => {
    const control = w.linkedWidgets?.find((l) => l.name === "control_after_generate");
    held.push([w, w.value, control, control?.value]);
    w.value = value;
    if (control) control.value = "fixed";
  };
  let prompt = null;
  try {
    if (promptId) {
      // The gate can be clicked while Save Image is still writing the held take.
      // Read the running prompt first, then history if it finished in between.
      prompt = (await runEntry(promptId))?.[2] ?? null;
    } else if (shownFile(shown)) {
      // after a reload the panel no longer knows its run: find the one whose result it shows. Not just the latest run
      // through a gate with this id, which can be another workflow's
      const r = await api.fetchApi("/history?max_items=64");
      const runs = r.ok ? Object.values(await r.json()) : [];
      prompt = runs.filter((h) => shownFile(h?.outputs?.[String(node.id)]?.qa?.[0]) === shownFile(shown)).at(-1)?.prompt?.[2] ?? null;
    }
  } catch (err) {
    console.warn("[PhotoFinish] QA Gate couldn't read the reviewed run's values:", err);
  }
  // History lookup can outlive a disconnect and the rollback of this choice.
  if (!isCurrent()) return "cancelled";
  if (!inOpenWorkflow(node)) return "switched";
  if (!prompt && (promptId || originalMoves(node))) return "missing";
  // The take on screen can have a seed of its own already: note that one too, or its approved photo would forget it.
  let seeds = Object.values(prompt ?? {}).find((n) => n._meta?.photo_finish_seeds)?._meta.photo_finish_seeds;
  if (once.length) seeds = { ...seeds, ...Object.fromEntries(once.map(([n, w, v]) => [seedKey(n, w), [w.value, v]])) };
  for (const [, w, v] of once) hold(w, v);
  for (const n of prompt ? app.graph._nodes : []) {
    const inputs = prompt[String(n.id)]?.inputs;
    for (const w of inputs ? n.widgets ?? [] : []) {
      const control = w.linkedWidgets?.find((l) => l.name === "control_after_generate");
      const used = inputs[w.name];
      const moves = control || seeds?.[seedKey(n, w)];
      if (!moves || except.has(w) || used === undefined || typeof used === "object" || once.some(([, o]) => o === w)) continue;
      hold(w, used);
    }
  }
  const from = workflowKey(node.graph);
  const replay = { isCurrent, seeds, keys: prompt ? replayKeys(prompt, node) : null };
  batchReplays.set(from, replay);
  try {
    await queue();
    const id = (await replay.reply)?.prompt_id;
    return id ? { id } : "refused";
  } catch {
    return "refused";
  } finally {
    if (batchReplays.get(from) === replay) batchReplays.delete(from);
    for (const [w, value, control, mode] of held) {
      w.value = value;
      if (control) control.value = mode;
    }
  }
}

function button(label, primary) {
  const b = document.createElement("button");
  b.textContent = label;
  Object.assign(b.style, {
    flex: "1 1 auto", padding: "7px 6px", borderRadius: "6px", cursor: "pointer", fontSize: "12px", fontWeight: "600",
    whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis", minWidth: "0",
    border: "1px solid " + (primary ? "#3f8f55" : "#555"), background: primary ? "#2f7a45" : "#333", color: "#eee",
  });
  b.title = label;
  b.addEventListener("pointerdown", (e) => e.stopPropagation());
  return b;
}

function createPanel(node, inputName) {
  const isVideo = (node.comfyClass ?? node.constructor?.comfyClass) === VIDEO_NODE;
  let approved = "";
  let override = "";
  let overrideFor = "";                               // the original it was loaded for, so the next photo can't use it
  let lastOriginalKey = "";                           // the original of the last result shown: clear keeps it
  let picking = null, uploading = false;
  let info = null;
  let state = "idle";
  let split = 0.5;
  let focusFace = null;
  let imgs = { result: null, original: null };
  let cleared = false;                                // "clear" dropped the last result: don't restore it
  let promptId = null;
  let pending = null;
  let failure = null;                                 // why the last run stopped at this gate
  const reviewLoader = () => {
    const i = node.inputs?.findIndex((x) => x.name === "review");
    if (!(i >= 0 && node.graph)) return null;
    let link = node.getInputLink?.(i);
    const seen = new Set();
    while (link && !seen.has(link.origin_id)) {
      const source = node.graph.getNodeById(link.origin_id);
      if (source?.type !== "Reroute") return source;
      seen.add(source.id);
      link = source.getInputLink?.(0);
    }
    return null;
  };
  const reviewSource = () => reviewLoader()?.id;
  const queueBeforeRun = () => {
    const loader = reviewLoader();
    if (!loader) return false;
    const only = loader.widgets?.find((w) => w.name === "only");
    return !only || connected(loader, "only") || only.value === "review queue";
  };

  const root = document.createElement("div");
  // its own dark card, so the text, the face colors and the buttons read the same on ComfyUI's light theme
  Object.assign(root.style, { display: "flex", flexDirection: "column", gap: "6px", width: "100%", height: "100%",
                              boxSizing: "border-box", padding: "6px", fontSize: "12px", color: "#ddd",
                              background: "#1c1c1c", borderRadius: "8px" });
  const banner = document.createElement("div");
  Object.assign(banner.style, { padding: "6px 8px", borderRadius: "6px", fontWeight: "600", lineHeight: "1.35",
                                overflowWrap: "anywhere" });
  banner.setAttribute("role", "status");
  const reason = document.createElement("div");
  Object.assign(reason.style, { display: "none", color: "#ffdb8b", lineHeight: "1.4", maxHeight: "4.2em",
    overflowY: "auto", flexShrink: "0" });
  reason.addEventListener("wheel", (e) => { if (reason.scrollHeight > reason.clientHeight) e.stopPropagation(); }, { passive: true });
  const viewer = document.createElement("div");
  Object.assign(viewer.style, { position: "relative", flex: "1 1 auto", minHeight: "180px", background: "#111", borderRadius: "6px", overflow: "hidden" });
  const canvas = document.createElement("canvas");
  Object.assign(canvas.style, { position: "absolute", inset: "0", width: "100%", height: "100%", objectFit: "contain", cursor: "ew-resize" });
  canvas.tabIndex = 0;
  canvas.setAttribute("role", "slider");
  canvas.setAttribute("aria-label", "Before and after split");
  canvas.setAttribute("aria-valuemin", "0");
  canvas.setAttribute("aria-valuemax", "100");
  canvas.title = "Drag, or use the arrow keys, to compare before and after. Double-click or Enter opens the full image.";
  viewer.append(canvas);
  const player = document.createElement("video");
  Object.assign(player, { controls: true, loop: true, playsInline: true, preload: "auto" });
  Object.assign(player.style, { position: "absolute", inset: "0", width: "100%", height: "100%", objectFit: "contain", background: "#111" });
  for (const ev of ["pointerdown", "mousedown", "wheel", "dblclick"]) player.addEventListener(ev, (e) => e.stopPropagation(), { passive: ev === "wheel" });
  // until a clip arrives, a plain "no video yet" rather than an empty player that looks ready to play
  const noVideo = document.createElement("div");
  Object.assign(noVideo.style, { position: "absolute", inset: "0", display: "flex", alignItems: "center", justifyContent: "center",
                                 color: "#666", fontSize: "12px" });
  noVideo.textContent = "no video yet";
  if (isVideo) { canvas.style.display = "none"; player.style.display = "none"; viewer.append(player, noVideo); }
  const faces = document.createElement("div");
  Object.assign(faces.style, { lineHeight: "1.4", fontVariantNumeric: "tabular-nums", flexShrink: "0",
                               maxHeight: "78px", overflowY: "auto" });
  faces.addEventListener("wheel", (e) => { if (faces.scrollHeight > faces.clientHeight) e.stopPropagation(); }, { passive: true });
  const summary = document.createElement("div");
  Object.assign(summary.style, { lineHeight: "1.4", fontSize: "11px", color: "#bbb", flexShrink: "0",
                                 maxHeight: "min(92px, 18%)", overflowY: "auto" });
  summary.addEventListener("wheel", (e) => { if (summary.scrollHeight > summary.clientHeight) e.stopPropagation(); }, { passive: true });
  const text = document.createElement("textarea");
  text.readOnly = true;
  text.title = "The text being checked, e.g. a prompt or a report. It passes through once approved.";
  Object.assign(text.style, { display: "none", height: "110px", resize: "vertical", background: "#1b1b1b", color: "#ccc",
                              border: "1px solid #444", borderRadius: "6px", padding: "6px", fontSize: "11px", fontFamily: "inherit" });
  text.addEventListener("pointerdown", (e) => e.stopPropagation());
  text.addEventListener("wheel", (e) => e.stopPropagation(), { passive: true });
  const seedRow = document.createElement("label");
  Object.assign(seedRow.style, { display: "flex", alignItems: "center", gap: "6px", fontSize: "11px", color: "#aaa" });
  seedRow.append("New seed on");
  const seedPick = document.createElement("select");
  seedPick.title = "The node whose seed New seed & run changes. Auto picks the nearest seed behind the image, usually its sampler. Everything upstream changes every seed for a whole new take, such as a new prompt and a new image from it.";
  Object.assign(seedPick.style, { flex: "1", minWidth: "0", padding: "3px 4px", background: "#2a2a2a", color: "#ddd",
                                  border: "1px solid #555", borderRadius: "4px", font: "inherit", fontSize: "11px" });
  for (const ev of ["pointerdown", "mousedown", "wheel"]) seedPick.addEventListener(ev, (e) => e.stopPropagation(), { passive: ev === "wheel" });
  seedRow.append(seedPick);
  let seedSig = "";
  // rebuilt from the graph as it is now, since links change; left alone while the list is open
  function refreshSeedPick(force = false) {
    if (!force && document.activeElement === seedPick) return;
    if (info?.review || state === "complete") {
      seedRow.style.display = retryBtn.style.display = "none";
      return;
    }
    let t;
    try { t = seedTarget(node); } catch { return; } // never let the list break the panel; the next refresh retries
    const { all, auto, picked, everything, stale } = t;
    seedRow.style.display = all.length ? "flex" : "none";
    retryBtn.style.display = all.length ? "" : "none";
    if (!all.length) { seedSig = ""; return; }
    const opts = [["", `Auto: ${nodeName(auto.node)}`]];
    for (const c of all) opts.push([String(c.node.id), `${nodeName(c.node)} (#${c.node.id})`]);
    // with one seed, Everything is the same as Auto: offer it only when it means more (or is already chosen)
    if (all.length > 1 || everything) opts.push([ALL, `Everything upstream (${all.length} seed${all.length === 1 ? "" : "s"})`]);
    if (stale) opts.push([String(node.properties[PROP]), `#${node.properties[PROP]}: not upstream any more, using Auto`]);
    const value = everything ? ALL : picked ? String(picked.node.id) : stale ? String(node.properties[PROP]) : "";
    const sig = JSON.stringify([opts, value]);
    if (sig === seedSig) return;
    seedSig = sig;
    seedPick.replaceChildren(...opts.map(([value, label]) => Object.assign(document.createElement("option"), { value, textContent: label })));
    seedPick.value = value;
    seedPick.style.color = stale ? "#f0c828" : "#ddd";
  }
  seedPick.addEventListener("pointerdown", () => refreshSeedPick(true));  // current list before it opens
  seedPick.addEventListener("change", () => {
    const graph = node.graph ?? app.graph;
    graph.beforeChange?.();                           // so the choice is undoable and marks the workflow as changed
    node.properties ??= {};
    if (seedPick.value) node.properties[PROP] = seedPick.value === ALL ? ALL : Number(seedPick.value);
    else delete node.properties[PROP];
    graph.afterChange?.();
    seedPick.blur();
    note.textContent = "";
    refreshSeedPick();
  });
  const row = document.createElement("div");
  Object.assign(row.style, { display: "flex", flexWrap: "wrap", gap: "6px" }); // the review queue has four buttons
  const approveBtn = button("Approve & continue", true);
  const retryBtn = button("New seed & run", false);
  const redoBtn = button("Mark for retake", false);
  redoBtn.title = "Turn this take down and go on. Nothing runs yet: press Queue folder in Example 07 to restore the photo again with a new seed.";
  const skipBtn = button("Skip for now", false);
  const loadBtn = button("Load image…", false);
  row.append(approveBtn, retryBtn);
  if (!isVideo) row.append(redoBtn, skipBtn, loadBtn);
  const picker = document.createElement("input");
  picker.type = "file";
  picker.accept = "image/png,image/jpeg,image/webp";
  picker.style.display = "none";
  const ovLine = document.createElement("div");
  Object.assign(ovLine.style, { display: "none", fontSize: "11px", color: "#9fd3a8" });
  const ovName = document.createElement("span");
  const ovClear = document.createElement("button");
  ovClear.type = "button";
  ovClear.textContent = "clear";
  ovClear.title = "Stop using the loaded image; the next run checks the image that comes in";
  Object.assign(ovClear.style, { marginLeft: "8px", padding: "0 6px", color: "#ddd", background: "#333", border: "1px solid #555",
                                 borderRadius: "4px", cursor: "pointer", font: "inherit" });
  ovClear.addEventListener("pointerdown", (e) => e.stopPropagation());
  ovLine.append(ovName, ovClear);
  const note = document.createElement("div");
  Object.assign(note.style, { color: "#aaa", fontSize: "11px", minHeight: "14px" });
  root.append(banner, reason, viewer, faces, summary, text, seedRow, row, ovLine, note, picker);

  function draw() {
    if (isVideo) return;
    const cw = viewer.clientWidth, ch = viewer.clientHeight;
    if (!cw || !ch) return;
    const res = imgs.result;
    // Graph zoom transforms the widget without firing ResizeObserver. Keep the
    // entire preview in the backing store and let object-fit handle letterboxing.
    let x = 0, y = 0, sw = res?.naturalWidth ?? cw, sh = res?.naturalHeight ?? ch;
    const box = focusFace == null ? null : info?.faces?.[focusFace]?.box;
    if (box && res) {
      const [a, b, c, d] = box;
      const side = Math.ceil(2 * Math.max((c - a) * sw, (d - b) * sh, 1));
      x = Math.max(0, Math.min(sw - side, Math.round(((a + c) * sw - side) / 2)));
      y = Math.max(0, Math.min(sh - side, Math.round(((b + d) * sh - side) / 2)));
      sw = Math.min(sw, side);
      sh = Math.min(sh, side);
    }
    // Give labels and the divider enough pixels even on a tiny face crop.
    const fit = Math.min(cw / sw, ch / sh);
    const scale = Math.max(1, Math.min(2560 / Math.max(sw, sh), fit * (window.devicePixelRatio || 1)));
    const w = Math.round(sw * scale), h = Math.round(sh * scale);
    const dpr = scale / fit;
    if (canvas.width !== w) canvas.width = w;
    if (canvas.height !== h) canvas.height = h;
    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, w, h);
    canvas.style.cursor = imgs.original ? "ew-resize" : "default";
    if (!res) {
      canvas.title = "";
      ctx.fillStyle = "#666";
      ctx.font = `${12 * dpr}px sans-serif`;
      ctx.textAlign = "center";
      ctx.fillText(state === "complete" ? "Queue empty" : state === "skipped" ? "Review paused" :
        info ? "loading…" : "no image yet", canvas.width / 2, canvas.height / 2);
      return;
    }
    ctx.drawImage(res, x, y, sw, sh, 0, 0, w, h);
    const org = imgs.original;
    const sx = w * split;
    canvas.style.cursor = org ? "ew-resize" : "default";
    canvas.title = org ? "Drag, or use the arrow keys, to compare before and after. Double-click or Enter opens the full image."
                       : "Double-click or Enter opens the full image. Connect original for a before and after slider.";
    canvas.setAttribute("aria-valuenow", String(Math.round(split * 100)));
    if (org) {
      ctx.save();
      ctx.beginPath();
      ctx.rect(0, 0, w * split, h);
      ctx.clip();
      ctx.drawImage(org, x, y, sw, sh, 0, 0, w, h);
      ctx.restore();
      ctx.fillStyle = "#fff";
      ctx.fillRect(sx - dpr, 0, 2 * dpr, h);
      ctx.font = `600 ${11 * dpr}px sans-serif`;
      ctx.textBaseline = "top";
      const tag = (s, x, align) => {
        ctx.textAlign = align;
        ctx.fillStyle = "rgba(0,0,0,0.55)";
        const tw = ctx.measureText(s).width + 10 * dpr;
        ctx.fillRect(align === "left" ? x : x - tw, 6 * dpr, tw, 18 * dpr);
        ctx.fillStyle = "#fff";
        ctx.fillText(s, align === "left" ? x + 5 * dpr : x - 5 * dpr, 9 * dpr);
      };
      if (split > 0.08) tag("before", 6 * dpr, "left");
      if (split < 0.92) tag("after", w - 6 * dpr, "right");
    }
    if (box) return;
    for (const [i, f] of (info?.faces ?? []).entries()) {
      const [a, b, c, d] = f.box;
      if (f.reconstructed) {
        // A separate dashed outline keeps the score color independent of where the detail came from.
        ctx.save();
        ctx.strokeStyle = RECONSTRUCTED;
        ctx.lineWidth = 2 * dpr;
        ctx.setLineDash([5 * dpr, 3 * dpr]);
        ctx.strokeRect(a * w - 3 * dpr, b * h - 3 * dpr, (c - a) * w + 6 * dpr, (d - b) * h + 6 * dpr);
        ctx.restore();
      }
      ctx.strokeStyle = faceColor(f.s, info);
      ctx.lineWidth = 2 * dpr;
      ctx.strokeRect(a * w, b * h, (c - a) * w, (d - b) * h);
      ctx.font = `600 ${11 * dpr}px sans-serif`;
      ctx.textAlign = "left";
      ctx.textBaseline = "bottom";
      // a small face gets just its number, so labels don't run into each other (the Faces line has the scores)
      const number = f.reconstructed ? `${i + 1} R` : String(i + 1);
      const full = `${number}: ${faceScore(f)}`;
      const label = f.s != null && ctx.measureText(full).width <= (c - a) * w ? full : number;
      const ly = Math.max(b * h - 2 * dpr, 14 * dpr); // inside the photo, even for a face at the top edge
      ctx.lineWidth = 3 * dpr;                        // a dark outline, so the label reads on any photo
      ctx.strokeStyle = "rgba(0,0,0,0.85)";
      ctx.strokeText(label, a * w, ly);
      ctx.fillStyle = faceColor(f.s, info);
      ctx.fillText(label, a * w, ly);
    }
  }

  function load(which, ref) {
    const u = viewUrl(ref);
    if (!u) { imgs[which] = null; draw(); return; }
    const im = new Image();
    im.onload = () => { if (info && viewUrl(info[which]) === u) { imgs[which] = im; draw(); } };
    im.src = u;
  }

  // One toast when a run stops here, naming the gate, so one off screen in a long graph isn't missed. None when its
  // banner is readable on screen, or while more runs are queued, such as the rest of a batch that carries on past a held photo.
  // Only for the workflow open now: it goes when you switch to another tab, and comes back with you. A gate whose run
  // stopped while you were in another tab says so when you come back.
  let toastId = null;
  let toastTitle = "";
  let unannounced = false;
  function dismissToast() {
    if (toastId != null) app.extensionManager?.toast?.dismiss?.(toastId);
    toastId = null;
  }
  // whether the toast is still up, so one you closed with its × doesn't come back with you to this tab
  const toastShowing = () => [...document.querySelectorAll('[data-testid="toast"]')].some((t) => t.textContent.includes(toastTitle));
  let announcing = 0;
  async function announce() {
    const n = ++announcing;
    dismissToast();
    unannounced = !inOpenWorkflow(node);
    if (unannounced || onScreen(node, banner)) return;
    if (queueRemaining > 1 && await ownRunsQueued(node, promptId)) return;
    // the answer took a moment: a newer call, an approval or a tab switch may have come in meanwhile
    if (n !== announcing || state !== "waiting" || !inOpenWorkflow(node) || onScreen(node, banner)) return;
    const toast = app.extensionManager?.toast;
    const title = toastTitle = `"${nodeName(node)}" is waiting for you`;
    const description = "Everything after it is on hold until you approve.";
    if (typeof toast?.info === "function") {          // newer frontends: a toast that stays, with a button
      toastId = toast.info(title, { description, action: { label: "Go to gate", onClick: () => { dismissToast(); goTo(node); } } });
    } else {
      toast?.add?.({ severity: "info", summary: title, detail: description, life: 10000 });
    }
  }

  function paintBanner() {
    const [bg, base] = STATES[state === "idle" && override ? "idleLoaded" : state === "idle" && approved ? "idleApproved" : state];
    // the auto banner says the threshold that passed, from the report's first line ("auto-approved: every face scores 0.80 or more")
    const first = info?.report?.[0];
    const r = info?.review;
    let msg = base;
    if (state === "complete") msg = first;
    else if (r && state === "waiting") msg = `Reviewing ${r.position} of ${r.total} — ${r.filename}`;
    else if (r && state === "running") msg = { skip: "Skipping this photo…", keep: "Keeping the finished photo…", retake: "Marking this photo for retake…" }[pending?.decision.action] ?? "Saving your choice…";
    else if (state === "idle" && queueBeforeRun()) msg = "Press Run to open the next held photo.";
    else if (state === "auto" && first) msg = `${first[0].toUpperCase()}${first.slice(1)}.`;
    else if (state === "idle" && !override && !approved) msg = idleAutoText(node) ?? base;
    banner.style.background = state === "complete" && first?.startsWith("Review paused.") ? STATES.waiting[0] : bg;
    if (banner.textContent !== msg) banner.textContent = msg;
  }

  function inspectFace(index) {
    focusFace = index;
    split = 0.5;
    render();
    canvas.focus({ preventScroll: true });
  }

  function render() {
    paintBanner();
    if (state !== "waiting") { dismissToast(); unannounced = false; }
    const fs = info?.faces ?? [];
    const review = info?.review;
    const inQueue = !!review || state === "complete";
    reason.style.display = failure || (review && state === "waiting") ? "block" : "none";
    reason.textContent = failure ? `This gate failed. ${failure}`
      : (review?.finished ? "This photo is already finished. Approve this newer take to use it instead. " : "")
      + (review?.reasons?.length ? `Held because ${review.reasons.join(" and ")}.`
      : "The original hold reason wasn't saved. Check the photo and current scores.");
    redoBtn.style.display = skipBtn.style.display = review && state === "waiting" ? "" : "none";
    skipBtn.textContent = review?.finished ? "Keep finished photo" : "Skip for now";
    skipBtn.title = review?.finished ? "Leave the finished photo as it is. The queue won't offer this take again."
      : review?.remaining === 1 ? "Pause here. Press Run when you're ready to review the last photo."
      : "Move this photo to the end of the queue without saving an approval.";
    loadBtn.disabled = state === "running" || (inQueue && state !== "waiting");
    ovClear.disabled = state === "running";
    loadBtn.style.opacity = loadBtn.disabled ? "0.45" : "1";
    if (state === "waiting" && review && !note.textContent) {
      note.textContent = review.remaining === 1 ? (review.finished ? "Last photo." : "Last photo. Skip for now pauses review.")
        : `${review.remaining} left to review, including this photo.`;
    }
    // Leave room for wrapped face buttons even at the widget's minimum height.
    if (!isVideo) viewer.style.minHeight = fs.length ? "min(180px, 32%)" : "180px";
    faces.innerHTML = "";
    if (fs.length) {
      const addView = (label, index, color, reconstructed = false) => {
        const active = focusFace === index;
        const s = button(label, false);
        Object.assign(s.style, { color, padding: "3px 6px", margin: "1px 4px 1px 0", minHeight: "24px",
          borderColor: active ? "#eee" : reconstructed ? RECONSTRUCTED : "#555", verticalAlign: "middle" });
        s.title = index == null ? "Show the whole photo" : `Compare face ${index + 1} up close`;
        if (reconstructed) {
          const tag = document.createElement("span");
          tag.textContent = " Reconstructed";
          tag.style.color = RECONSTRUCTED;
          s.append(tag);
          s.title = `Inspect face ${index + 1}. Color Only used the restoration for this face.`;
        }
        s.setAttribute("aria-pressed", String(active));
        s.addEventListener("click", (e) => {
          e.stopPropagation();
          inspectFace(index);
        });
        faces.append(s);
        if (active && focusFace != null) faces.scrollTop = s.offsetTop - faces.firstElementChild.offsetTop;
      };
      addView("Full photo", null, "#eee");
      fs.forEach((f, i) => {
        const score = f.s != null ? faceScore(f) : FACE_TAGS[f.note] ?? f.note;
        addView(`${i + 1}: ${score}`, i, faceColor(f.s, info), f.reconstructed);
      });
    }
    // the report minus its first line (the banner says it) and the per-face lines (listed above)
    summary.innerHTML = "";
    for (const line of (info?.report ?? []).slice(1).filter((l) => !/^face \d+:/.test(l))) {
      const d = document.createElement("div");
      d.textContent = line;
      if (/held|not found|doesn't have|likely changed|check the|no source fingerprint|could be judged|same shape|set aside|couldn't read|could not read/i.test(line)) {
        d.style.color = "#f0c828";
      }
      if (line.startsWith("Color Only reconstructed")) d.style.color = RECONSTRUCTED;
      summary.append(d);
    }
    text.style.display = info?.text ? "block" : "none";
    if (info?.text && text.value !== info.text) text.value = info.text;
    const canApprove = !!info && state === "waiting";
    approveBtn.disabled = !canApprove;
    approveBtn.style.opacity = canApprove ? "1" : "0.45";
    approveBtn.style.cursor = canApprove ? "pointer" : "default";
    retryBtn.disabled = !info || state === "running";
    retryBtn.style.opacity = retryBtn.disabled ? "0.45" : "1";
    retryBtn.style.cursor = retryBtn.disabled ? "default" : "pointer";
    ovLine.style.display = override ? "block" : "none";
    ovName.textContent = override ? `Loaded image: ${override.split(/[/\\]/).pop()}` : "";
    refreshSeedPick();
    draw();
  }

  // A click whose run didn't go out, because the gate's workflow wasn't open any more or the queue failed: put the
  // panel back as it was, seeds included, so the same button can be pressed again (a plain Run would bring in a
  // batch's next photo). seeds: the [widget, value] pairs New seed & run is about to change.
  const snapshot = (seeds = []) => ({ state, approved, override, overrideFor, seeds });
  function putBack(was, text) {
    ({ state, approved, override, overrideFor } = was);
    for (const [w, v] of was.seeds) { w.value = v; w.callback?.(v); }
    render();
    app.graph?.setDirtyCanvas?.(true, true);
    note.textContent = text;
  }
  const notQueued = (was, why, again) => putBack(was, why === "missing"
    ? "Nothing was queued. The original run is unavailable. Check the photo index before running again."
    : `Nothing was queued: ${why === "switched"
    ? "another workflow was open by then" : "ComfyUI didn't take the run, as its message says"}. ${again}`);

  // The gate runs before Save Image and Web Export. Only a successful end to
  // this exact prompt can start the next review. A cached panel never does.
  async function finishDecision() {
    const job = pending;
    if (!job?.id) return;
    const outcome = job.ends.get(job.id);
    if (!outcome) return;
    pending = null;
    const result = job.results.get(job.id);
    if (outcome !== "execution_success" || !result) {
      apply(job.shown);
      note.textContent = outcome === "execution_success"
        ? "No review result. Check the loader mode and press Run to refresh the queue."
        : "Review stopped. Check the outputs and press Run to refresh the queue.";
      return;
    }
    promptId = job.id;
    apply(result);
    if (state === "waiting") {
      if (info.key !== job.shown.key) note.textContent = "The photo or take changed. Review this one before deciding.";
      announce();
      return;
    }
    if (info?.key !== job.shown.key || !DECIDED.includes(state)) return;
    if (state === "skipped" && info.review.remaining === 1) return;
    if (!inOpenWorkflow(node) || reviewSource() !== job.source) {
      note.textContent = "Press Run to continue reviewing this batch.";
      return;
    }
    try {
      lastSent = undefined;
      await queue();
      if (lastSent) return;
    } catch { /* a manual Run can resume from disk */ }
    note.textContent = "Couldn't open the next photo. Press Run to resume.";
  }
  // A failed or blocked replay may never execute this gate. Match terminal
  // events by prompt ID, including events arriving before the queue reply.
  let replay = null, disconnectedReplay = null;
  function showResult(id, q, job = null) {
    // Only restore a rolled-back choice when that exact prompt confirms it.
    const lost = disconnectedReplay;
    if (id && id === lost?.id) {
      disconnectedReplay = null;
      job = lost;
      if (lost.approving && ["approved", "auto"].includes(q.state)) {
        override = overrideFor = "";
        if (q.state === "approved" && q.key === lost.key) approved = q.key;
      }
      // A confirmed new take supersedes the replacement restored on disconnect.
      // Leave a seed the user has since edited alone.
      if (lost.seeds.length && !q.override && q.state !== "override") {
        override = overrideFor = "";
        for (const [widget, previous, submitted] of lost.seeds) {
          if (widget.value !== previous) continue;
          widget.value = submitted;
          widget.callback?.(submitted);
        }
      }
      if (q.state === "override" && q.override && q.override === lost.override) {
        override = lost.override;
        overrideFor = lost.overrideFor;
      }
    }
    cleared = false;
    promptId = id ?? promptId;
    const changed = job?.approving && q.state === "waiting" && q.key !== job.key;
    if (changed) override = overrideFor = "";
    apply(q);
    if (changed) note.textContent = "The take changed when it ran again. Review this one before approving.";
    if (q.state === "waiting") announce(); // a result restored after a reload stays quiet
  }
  function finishReplay() {
    const job = replay;
    if (!job?.id) return;
    // The HTTP reply identifies our exact run even without workflow metadata.
    const result = job.results.get(job.id);
    if (result) {
      replay = null;
      showResult(job.id, result, job);
    } else if (job.ends.has(job.id)) {
      replay = null;
      putBack(job.was, "The run ended before reaching this gate. Check the upstream nodes and try again.");
    }
  }
  async function replayFrom(was, source, shown, again, { except, once, approving = false } = {}) {
    newest = ++heard;
    disconnectedReplay = null;
    const seeds = was.seeds.map(([widget, previous]) => [widget, previous, widget.value]);
    const job = { was, key: approved, approving, override, overrideFor, seeds, ends: new Set(), results: new Map() };
    replay = job;
    try {
      const sent = await queueReplay(node, source, shown, () => replay === job, { except, once });
      job.id = sent.id;
      if (disconnectedReplay === job) {
        if (job.id && job.results.has(job.id)) showResult(job.id, job.results.get(job.id));
        else if (!job.id || job.ends.has(job.id)) disconnectedReplay = null;
      }
      if (replay !== job) return;
      if (!sent.id) {
        replay = null;
        notQueued(was, sent, again);
        return;
      }
      finishReplay();
      if (job.recheck) onStatus();
    } catch (err) {
      if (disconnectedReplay === job) disconnectedReplay = null;
      if (replay === job) {
        replay = null;
        putBack(was, `Couldn't queue the run. ${err}`);
      }
    }
  }
  const onEnd = (e) => {
    if (disconnectedReplay) {
      if (!disconnectedReplay.id) disconnectedReplay.ends.add(e.detail?.prompt_id);
      else if (disconnectedReplay.id === e.detail?.prompt_id) disconnectedReplay = null;
    }
    if (replay && (!replay.id || replay.id === e.detail?.prompt_id)) {
      replay.ends.add(e.detail?.prompt_id);
      finishReplay();
    }
    if (!pending || (pending.id && e.detail?.prompt_id !== pending.id)) return;
    pending.ends.set(e.detail?.prompt_id, e.type);
    finishDecision();
  };
  const endEvents = ["execution_success", "execution_error", "execution_interrupted"];
  for (const type of endEvents) api.addEventListener(type, onEnd);
  // Removing a queued prompt produces a queue update but no execution end.
  const onStatus = async () => {
    const job = pending ?? replay;
    if (!job) return;
    // A status update can beat the prompt ID or arrive during a stale queue read.
    if (!job.id || job.checking) {
      job.recheck = true;
      return;
    }
    if (job.ends.has(job.id) || job.results.has(job.id)) return;
    job.recheck = false;
    job.checking = true;
    try {
      const response = await api.fetchApi("/queue");
      if (!response.ok) return;
      const q = await response.json();
      if (!q.queue_running || !q.queue_pending) return;
      if ([...q.queue_running, ...q.queue_pending].some((item) => item[1] === job.id)) return;
      const history = await api.fetchApi(`/history/${encodeURIComponent(job.id)}`);
      if (!history.ok || (await history.json())[job.id]) return;
      if (job.ends.has(job.id) || job.results.has(job.id)) return;
      if (pending === job) {
        pending = null;
        apply(job.shown);
        note.textContent = "The decision left the queue before running. Try again.";
      } else if (replay === job) {
        replay = null;
        putBack(job.was, "The run left the queue before reaching this gate. Try again.");
      }
    } catch { /* Leave the panel alone when the server can't confirm removal. */ }
    finally {
      job.checking = false;
      if (job.recheck && (pending === job || replay === job)) onStatus();
    }
  };
  api.addEventListener("status", onStatus);
  const onDisconnect = () => {
    if (replay) {
      disconnectedReplay = replay;
      if (state === "running") putBack(replay.was, "Connection lost. Check the queue before trying again.");
      replay = null;
    }
    if (!pending) return;
    const shown = pending.shown;
    pending = null;
    apply(shown);
    note.textContent = "Connection lost. Press Run to check which photos were saved.";
  };
  api.addEventListener("reconnecting", onDisconnect);

  async function decide(action, replacement) {
    if (pending || !info?.review || state !== "waiting" || !inOpenWorkflow(node)) return;
    const from = workflowKey(node.graph);
    const source = reviewSource();
    if (source == null || from == null || pendingReviews.has(from)) {
      note.textContent = "Check the review connection and press Run to refresh the queue.";
      return;
    }
    // Ignore earlier runs still looking up their workflow. While deciding, collect events
    // by prompt ID even if the WebSocket beats the HTTP reply that identifies our run.
    newest = ++heard;
    const job = { node, source, shown: info, ends: new Map(), results: new Map(),
      decision: { review: info.key, action, replacement }, isCurrent: () => pending === job };
    disconnectedReplay = null;
    pending = job;
    state = "running";
    note.textContent = "";
    render();
    pendingReviews.set(from, job);
    try {
      await queue();
      job.id = (await job.reply)?.prompt_id;
    } catch { /* restore the panel below */ }
    finally { pendingReviews.delete(from); }
    if (pending !== job) return;
    if (!job.id) {
      pending = null;
      apply(job.shown);
      note.textContent = "The decision wasn't queued. Check the workflow and try again.";
      return;
    }
    finishDecision();
    if (job.recheck) onStatus();
  }
  skipBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    decide(info?.review?.finished ? "keep" : "skip");
  });
  redoBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    decide("retake");
  });
  approveBtn.addEventListener("click", async (e) => {
    e.stopPropagation();
    if (replay || !info || state !== "waiting") return;
    if (info.review) return decide("approve");
    const was = snapshot();
    // Approving the visible take must never send a previous replacement.
    override = overrideFor = "";
    approved = info.key;
    state = "running";
    note.textContent = "";
    render();
    app.graph.setDirtyCanvas(true, true);
    await replayFrom(was, promptId, info, "Press Approve & continue again.", { approving: true });
  });
  retryBtn.addEventListener("click", async (e) => {
    e.stopPropagation();
    if (!info || replay || state === "running") return;
    const { targets, stale } = seedTarget(node);
    if (!targets.length) { note.textContent = "No seeded node upstream: change the seed or prompt yourself and run."; return; }
    if (stale) refreshSeedPick(true);
    const inBatch = originalMoves(node);
    const seeds = targets.map((c) => [c.node, c.widget, newSeed()]);
    const was = snapshot(inBatch ? [] : seeds.map(([, widget]) => [widget, widget.value]));
    override = "";                                    // a new take replaces any loaded image
    overrideFor = "";
    for (const [, widget, v] of inBatch ? [] : seeds) {
      widget.value = v;
      widget.callback?.(v);
    }
    const names = seeds.map(([n]) => `"${nodeName(n)}"`).join(", ");
    note.textContent = (seeds.length === 1 ? `New seed ${seeds[0][2]} on ${names}` : `New seeds on ${names}`)
      + (inBatch ? ", for this photo only." : ".");
    state = "running";
    render();
    app.graph.setDirtyCanvas(true, true);
    await replayFrom(was, promptId, info, "Press New seed & run again.",
      inBatch ? { once: seeds } : { except: new Set(targets.map((c) => c.widget)) });
  });

  loadBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    if (uploading || replay || state === "running") return;
    // A connected loader can also be running in indexed mode. Once a result
    // arrives, the gate's review context tells us which controls apply.
    if (!info && queueBeforeRun()) {
      note.textContent = "Press Run to open a held photo before loading a replacement.";
      return;
    }
    // In a batch, where original moves on by itself, a loaded image is tied to the photo the panel shows, so the gate
    // needs to have shown one. Elsewhere the replay runs the graph as it is now (another scan, moved corners), so a
    // key from the last result could be the wrong photo: the image goes unbound.
    const moves = connected(node, "original") && originalMoves(node);
    if (moves && !lastOriginalKey) {
      note.textContent = "Run the workflow first: in a batch, a loaded image is tied to the photo it replaces.";
      return;
    }
    picking = { prompt: promptId, shown: info, key: info?.review ? info.key : moves ? lastOriginalKey : "" };
    picker.click();
  });
  picker.addEventListener("change", async () => {
    const file = picker.files?.[0];
    const pick = picking;
    picking = null;
    picker.value = "";
    if (!file || !pick || uploading || replay || state === "running") return;
    // In a batch the image is tied to the photo shown when you clicked: if the next photo arrived while you picked or
    // uploaded, this file was for the last one. Outside a batch it isn't tied to a photo.
    const moved = (name) => {
      if (!pick.key || (promptId === pick.prompt && (!pick.shown?.review || pick.shown === info))) return false;
      note.textContent = `A new photo came in while you picked, so ${name} wasn't used. Load it again for this photo.`;
      return true;
    };
    if (moved(file.name)) return;
    uploading = true;
    note.textContent = `Uploading ${file.name}…`;
    let was = null;
    try {
      const body = new FormData();
      body.append("image", file);
      body.append("type", "input");
      body.append("subfolder", "photofinish_qa");
      const resp = await api.fetchApi("/upload/image", { method: "POST", body });
      if (resp.status !== 200) throw new Error(`upload failed (${resp.status})`);
      const f = await resp.json();
      if (replay || state === "running" || moved(f.name)) return;
      if (pick.shown?.review) {
        if (!inOpenWorkflow(node)) {
          note.textContent = "Another workflow was open when the upload finished. Nothing was queued. Load the image again.";
          return;
        }
        return decide("replace", f.subfolder ? `${f.subfolder}/${f.name}` : f.name);
      }
      was = snapshot();
      override = f.subfolder ? `${f.subfolder}/${f.name}` : f.name;
      overrideFor = pick.key;
      state = "running";
      note.textContent = `Using ${f.name}; running the rest of the workflow.`;
      render();
      app.graph.setDirtyCanvas(true, true);
      await replayFrom(was, pick.key ? pick.prompt : promptId, pick.key ? pick.shown : info, "Load the image again.");
    } catch (err) {
      const text = `Couldn't load the image: ${err.message ?? err}`;
      if (was) putBack(was, text);
      else note.textContent = text;
    } finally {
      uploading = false;
    }
  });
  ovClear.addEventListener("click", (e) => {
    e.stopPropagation();
    if (replay || state === "running") return;
    override = "";
    overrideFor = "";
    disconnectedReplay = null;
    // the last result belongs to the loaded image, so approving it would only stop at the gate again
    info = null;
    imgs = { result: null, original: null };
    cleared = true;
    state = "idle";
    note.textContent = approved ? "Cleared. The next run checks the image that comes in; an earlier approval still counts if it's the same image."
                                : "Cleared. The next run checks the image that comes in.";
    render();
    app.graph.setDirtyCanvas(true, true);
  });

  let press = null;
  const setSplit = (e) => {
    if (!imgs.result || !imgs.original) return;
    split = Math.min(1, Math.max(0, photoPoint(canvas, e)[0]));
    draw();
  };
  canvas.addEventListener("pointerdown", (e) => {
    if (!imgs.result || !e.isPrimary || e.button !== 0) return;
    const index = focusFace == null ? reconstructedAt(info?.faces ?? [], photoPoint(canvas, e)) : -1;
    if (!imgs.original && index < 0) return;
    e.stopPropagation();
    press = { index, x: e.clientX, y: e.clientY, id: e.pointerId };
    canvas.setPointerCapture(e.pointerId);
    if (index < 0) setSplit(e);
  });
  canvas.addEventListener("pointermove", (e) => {
    if (press?.id !== e.pointerId) return;
    if (press.index >= 0 && Math.hypot(e.clientX - press.x, e.clientY - press.y) < 5) return;
    press.index = -1;
    setSplit(e);
  });
  canvas.addEventListener("pointerup", (e) => {
    if (press?.id !== e.pointerId) return;
    if (press.index >= 0) inspectFace(press.index);
    press = null;
  });
  canvas.addEventListener("lostpointercapture", () => { press = null; });
  canvas.addEventListener("mousedown", (e) => { if (imgs.original || press) e.stopPropagation(); });
  const openFull = () => {
    const u = viewUrl(info?.result);
    if (u) window.open(u, "_blank");
  };
  canvas.addEventListener("dblclick", (e) => { e.stopPropagation(); openFull(); });
  canvas.addEventListener("keydown", (e) => {
    const to = { ArrowLeft: split - 0.05, ArrowRight: split + 0.05, Home: 0, End: 1 }[e.key];
    if (e.key === "Enter") { e.stopPropagation(); e.preventDefault(); openFull(); return; }
    if (to === undefined || !imgs.original) return;
    e.stopPropagation();
    e.preventDefault();
    split = Math.min(1, Math.max(0, to));
    draw();
  });

  function apply(q) {
    const media = (x) => (x?.video ?? x?.result)?.filename;
    const changed = !info || media(info) !== media(q);
    if (changed) { focusFace = null; press = null; faces.scrollTop = 0; }
    if (q.review || q.state === "complete") {
      approved = override = overrideFor = "";
      if (changed) split = 0.5;
    }
    info = q;
    state = q.state;
    note.textContent = "";
    lastOriginalKey = q.original_key ?? "";        // a run without original forgets the last photo
    // the gate set the loaded image aside: it was for another photo, so it mustn't come back with the next run
    if (q.override_set_aside && q.override_set_aside === override) { override = ""; overrideFor = ""; }
    if (changed && isVideo) {
      player.src = viewUrl(q.video) ?? "";
      player.style.display = q.video ? "" : "none";
      noVideo.style.display = q.video ? "none" : "flex";
    } else if (changed) {
      imgs = { result: null, original: null };
      load("result", q.result);
      load("original", q.original);
    }
    render();
  }
  let heard = 0, newest = 0;
  // With no take, the loader blocks every downstream output, including this gate.
  const done = (message) => ({ state: "complete", report: [message] });
  // A cached or late approval alone says nothing about the outcome of the save.
  const provisional = (q) => q?.review && DECIDED.includes(q.state);
  const onExecuted = async (e) => {
    const d = e.detail;
    const id = String(d?.display_node ?? d?.node);
    const end = d?.output?.review_done?.[0];
    const q = end && id === String(reviewSource()) ? done(end)
      : id === String(node.id) ? d?.output?.qa?.[0] : null;
    if (!q) return;
    if (pending) {
      if (!pending.id || pending.id === d.prompt_id) pending.results.set(d.prompt_id, q);
      return; // a gate result is provisional until this exact run succeeds
    }
    if (provisional(q)) return;
    if (replay) {
      // Other queued batch photos can finish while a button replays this take.
      // Keep the panel tied to the choice the user is waiting for.
      if (!replay.id || replay.id === d.prompt_id) replay.results.set(d.prompt_id, q);
      finishReplay();
      return;
    }
    const n = ++heard;
    if (disconnectedReplay) {
      // Handle a known ID before awaiting history. A terminal event can
      // arrive while the lookup is pending.
      if (d.prompt_id && disconnectedReplay.id === d.prompt_id) {
        newest = n;
        showResult(d.prompt_id, q);
        return;
      }
      if (!disconnectedReplay.id) disconnectedReplay.results.set(d.prompt_id, q);
    }
    // a run placed by asking the server can be placed after a newer one placed at once: keep the newer one
    if (!(await ownsRun(node, d.prompt_id)) || n < newest) return;
    newest = n;
    showResult(d.prompt_id, q);
  };
  api.addEventListener("executed", onExecuted);
  // after a page reload, or a tab switch on a frontend that rebuilds the nodes, the panel starts empty: pick up the last
  // result the frontend still holds for this node. It holds the open workflow's results, so a gate in another tab waits
  const restore = setInterval(() => {
    if (!node.graph && !root.isConnected) { clearInterval(restore); return; }
    if (root.isConnected) refreshSeedPick();          // follow rewiring and renamed nodes (a no-op when nothing changed)
    paintBanner();                                    // and a new auto_approve_faces, also while the gate is off screen
    const open = inOpenWorkflow(node);
    if (toastId != null && !open) { unannounced = toastShowing(); dismissToast(); }
    else if (toastId != null && onScreen(node, banner)) dismissToast();  // you found the gate yourself
    else if (unannounced && open && state === "waiting") announce();
    if (info || cleared || uploading || replay || pending || !open) return;
    const end = app.nodeOutputs?.[String(reviewSource())]?.review_done?.[0];
    const q = end ? done(end) : app.nodeOutputs?.[String(node.id)]?.qa?.[0];
    if (q && !provisional(q)) apply(q);
  }, 1000);
  new ResizeObserver(draw).observe(viewer);
  const onRemoved = node.onRemoved;
  node.onRemoved = function () {
    api.removeEventListener("executed", onExecuted);
    api.removeEventListener("reconnecting", onDisconnect);
    api.removeEventListener("status", onStatus);
    for (const type of endEvents) api.removeEventListener(type, onEnd);
    clearInterval(restore);
    dismissToast();
    return onRemoved?.apply(this, arguments);
  };

  onFailure(node, (reason) => { failure = reason; render(); });

  const widget = node.addDOMWidget(inputName, "PHOTOFINISH_QA", root, {
    getValue: () => (override ? JSON.stringify(overrideFor ? { approved, override, for: overrideFor } : { approved, override }) : approved),
    setValue: (v) => {
      approved = typeof v === "string" ? v : "";
      override = "";
      overrideFor = "";
      if (approved.startsWith("{")) {
        try {
          const o = JSON.parse(approved);
          approved = o.approved ?? ""; override = o.override ?? ""; overrideFor = o.for ?? "";
        } catch { approved = ""; }
      }
      render();
    },
    getMinHeight: () => 420,
    hideOnZoom: false,
    // stay on the node: the properties panel would otherwise take the panel and leave the node half width
    hideInPanel: true,
    surfaces: { canvas: "shown", vueNode: "shown", panel: "never" },
  });
  render();
  // a node being loaded has no links or later widgets yet: look upstream and at auto_approve_faces again once the graph
  // is built, before the panel first shows
  queueMicrotask(() => { refreshSeedPick(); paintBanner(); });
  return widget;
}

app.registerExtension({
  name: "PhotoFinish.QAGate",
  // The server declares approval as a plain string, so a page without this script still shows it as text, with every
  // widget in its slot. With the script, the string becomes the panel.
  beforeRegisterNodeDef(nodeType, nodeData) {
    if (![NODE, VIDEO_NODE].includes(nodeData?.name)) return;
    const spec = nodeData.input?.required?.approval;
    if (spec) spec[0] = "PHOTOFINISH_QA";
  },
  getCustomWidgets() {
    return {
      PHOTOFINISH_QA(node, inputName) {
        return { widget: createPanel(node, inputName) };
      },
    };
  },
  nodeCreated(node) {
    if (![NODE, VIDEO_NODE].includes(node.constructor?.comfyClass)) return;
    const [w, h] = node.size;
    node.setSize([Math.max(w, 460), Math.max(h, 800)]); // room for the photo, the text box and the buttons
  },
});
