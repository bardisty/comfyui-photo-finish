// Load Photo From Folder's Queue folder button: one run for each photo that needs one, without counting files, setting
// the batch count (which ComfyUI caps at 100) or resetting index. The server says which photos those are
// (photo_finish/routes.py). They go out as one batch of ComfyUI's own, which stops by itself on an error or when you
// open another workflow, and the button's hooks set index before each run.
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { gateSeeds, inOpenWorkflow, markFolderRuns, newSeed, seedKey } from "./qa_gate.js";

const NODE = "PhotoFinishLoadPhotoFromFolder";
const LABEL = "Queue folder";
const REVIEW = ["held for review", "review queue"]; // one photo per Run, so there's no folder to queue

const widgetOf = (node, name) => node.widgets?.find((w) => w.name === name);
const photos = (n) => (n === 1 ? "1 photo" : `${n} photos`);
const toast = (severity, detail) => app.extensionManager?.toast?.add({ severity, summary: LABEL, detail, life: 10000 });

let job = null; // the folder being checked or queued, one at a time

// The loader's id in the prompt, and its folders as the server will get them.
async function readLoader(node) {
  const { output } = await app.graphToPrompt();
  const id = Object.keys(output).find((key) => key.split(":").pop() === String(node.id) && output[key].class_type === NODE);
  if (!id) throw new Error("This node is bypassed or muted.");
  const { inputs } = output[id];
  if (Array.isArray(inputs.index)) throw new Error("index comes from another node. Disconnect it first, so each run can load its own photo.");
  const value = (v) => (Array.isArray(v) ? output[v[0]]?.inputs?.value : v);
  const [folder, only, output_folder] = [inputs.folder, inputs.only, inputs.output_folder].map(value);
  if (typeof folder !== "string") throw new Error("folder comes from a node that only has it during a run. Type the folder into this node.");
  // without the output folder nobody can tell yet what's finished: queue every photo, and each run checks its own
  return { id, batch: { folder, only: typeof output_folder === "string" ? only : "every photo", output_folder: output_folder ?? "" } };
}

async function check(node, button, batch) {
  const all = { runs: [], retakes: [], seeds: {}, queued: 0, finished: 0, held: 0, problems: 0 };
  for (let start = 0; start != null;) {
    const r = await api.fetchApi(`/photo_finish/runs_needed?${new URLSearchParams({ ...batch, start })}`);
    const part = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(part.error ?? `Couldn't check the folder (HTTP ${r.status}). Restart ComfyUI and reload this page.`);
    if (!inOpenWorkflow(node)) throw new Error("Another workflow was opened, so nothing was queued.");
    for (const key of ["runs", "retakes"]) all[key].push(...part[key]);
    Object.assign(all.seeds, part.seeds);
    for (const key of ["queued", "finished", "held", "problems"]) all[key] += part[key];
    start = part.next;
    if (start != null) button.label = `Checking ${start} of ${part.total}…`;
    node.setDirtyCanvas?.(true, true);
  }
  return all;
}

// The seeds for one photo's run, as [node, widget, seed]: new ones for a retake, and later its own again.
function seedsFor(photo, { graph, targets, retakes, seeds }) {
  if (retakes.has(photo)) return targets.map(({ node, widget }) => [node, widget, newSeed()]);
  return Object.entries(seeds[photo] ?? {}).flatMap(([key, [batch, own]]) => {
    const node = graph.nodes.find((n) => key.startsWith(`${n.id}.`));
    const widget = node?.widgets?.find((w) => seedKey(node, w) === key);
    return widget?.value === batch ? [[node, widget, own]] : []; // you changed the batch's seed: that one counts
  });
}

function putBack(changed) {
  // a seed set to change by itself has moved on already
  for (const [widget, was, set] of changed.splice(0)) if (widget.value === set) widget.value = was;
}

// What ComfyUI's own "5 jobs added to queue" leaves out, or nothing.
function describe({ runs, retakes, queued, finished, held, problems }, targets) {
  const lines = [runs.length ? `Queued ${photos(runs.length)}.` : "Nothing to queue."];
  if (queued) lines.push(`${queued} already in the queue.`);
  if (finished) lines.push(`${finished} finished.`);
  if (held) lines.push(`${held} waiting for review in Example 10.`);
  if (problems) lines.push(`${problems} can't be matched or read. Example 07b says why.`);
  if (retakes.length) {
    lines.push(targets.length ? `${photos(retakes.length)} marked for retake, with a new seed.`
      : `${photos(retakes.length)} marked for retake, but QA Gate has no seed to change. Change your sampler's seed, or the result will be the same.`);
  }
  return runs.length && lines.length === 1 ? "" : lines.join(" ");
}

async function queueFolder(node, button) {
  if (job) return;
  const index = widgetOf(node, "index");
  const start = index.value;
  const changed = []; // seeds to put back, as [widget, value before, value for this run]
  job = { node, runs: [], queued: 0, changed };
  try {
    button.label = "Checking…";
    const { id, batch } = await readLoader(node);
    const found = await check(node, button, batch);
    const { runs, retakes, seeds } = found;
    const targets = retakes.length ? gateSeeds(node.graph) : [];
    Object.assign(job, { runs, retakes: new Set(retakes), seeds, targets, graph: node.graph, index, start, mark: { id, batch } });
    markFolderRuns(job.mark);
    if (runs.length) await app.queuePrompt(0, runs.length);
    // ComfyUI has already said why a batch stopped early
    const detail = job.queued === runs.length ? describe(found, targets) : "";
    if (detail) toast(found.problems ? "warn" : "info", detail);
  } catch (err) {
    toast("error", err.message);
  } finally {
    markFolderRuns(null);
    putBack(changed);
    index.value = start;
    job = null;
    button.label = LABEL;
    node.setDirtyCanvas?.(true, true);
  }
}

app.registerExtension({
  name: "PhotoFinish.QueueFolder",
  nodeCreated(node) {
    if (node.comfyClass !== NODE) return;
    const button = node.addWidget("button", "queue_folder", null, () => queueFolder(node, button), { serialize: false });
    button.label = LABEL;
    button.serialize = false; // not in the saved workflow either: the widgets after it keep their places
    button.tooltip = "Queue one run for every photo in the folder. With only on not finished, just the photos that still need one.";
    // ComfyUI calls these on every widget around each run of a batch, in order, so after index's own control.
    button.beforeQueued = () => {
      if (job?.node !== node || job.queued === job.runs.length) return;
      const photo = job.index.value = job.runs[job.queued];
      const own = seedsFor(photo, job);
      job.mark.seeds = own.length ? Object.fromEntries(own.map(([n, w, seed]) => [seedKey(n, w), [w.value, seed]])) : undefined;
      for (const [, widget, seed] of own) {
        job.changed.push([widget, widget.value, seed]);
        widget.value = seed;
      }
    };
    button.afterQueued = () => {
      if (job?.node !== node || job.queued === job.runs.length) return;
      job.queued++;
      putBack(job.changed);
      button.label = `Queueing ${job.queued} of ${job.runs.length}…`;
      if (job.queued === job.runs.length) job.index.value = job.start; // before ComfyUI records the batch for undo
    };
    const only = widgetOf(node, "only");
    const sync = () => { button.hidden = REVIEW.includes(only?.value); };
    if (only) {
      const callback = only.callback;
      only.callback = function () {
        const r = callback?.apply(this, arguments);
        sync();
        return r;
      };
    }
    const onConfigure = node.onConfigure;
    node.onConfigure = function () {
      const r = onConfigure?.apply(this, arguments);
      sync(); // the saved value is in place by now
      return r;
    };
  },
});
