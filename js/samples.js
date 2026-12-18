// Copies an example's sample photos into ComfyUI's input folder as the example opens, so its Load Image nodes (and
// Example 07's folder) find them on the first run. The pack ships the photos in examples/media/, and ComfyUI serves
// the pack's examples folder at /api/workflow_templates/<pack folder>/. Each example lists its samples in
// extra.photo_finish_samples, one entry per node:
//   {"nodeId": 3, "widget": "image", "files": ["media/wedding_party_1920s.jpg"]}
//   {"nodeId": 3, "widget": "folder", "subfolder": "photo_finish_examples/shoebox", "files": ["media/shoebox/a.jpg", ...]}
// Without subfolder the one file goes straight into input/ and the widget holds its name; with it, every file goes
// into input/<subfolder>/ and the widget holds the folder. An entry is skipped once its widget names another photo or
// folder, so a saved copy of an example that loads your own photos never gets the samples back. A file already in
// the input folder is left as it is: nothing is replaced, and the workflow itself isn't changed. ComfyUI's own
// templates fetch their inputs the same way, from GitHub; this reads them from the installed pack, offline.
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const KEY = "photo_finish_samples";
// the pack's folder under custom_nodes, as ComfyUI serves this script: photo-finish for a registry install,
// comfyui-photo-finish for a clone
const PACK = decodeURIComponent(import.meta.url.match(/\/extensions\/([^/?#]+)\//)?.[1] ?? "photo-finish");
// input files found this session, so switching workflow tabs doesn't ask again (one deleted since comes back after a
// page reload)
const present = new Set();
const warned = new Set();

// a relative path with forward slashes, inside its folder: workflows come from anywhere
const isRelative = (p) => typeof p === "string" && p !== "" && !/(^|\/)\.\.(\/|$)|^\/|\\|:/.test(p);
const baseName = (p) => p.slice(p.lastIndexOf("/") + 1);
const timeout = (ms) => AbortSignal.timeout?.(ms);

// Where a sample's widget sits in a workflow saved without names: first on both loaders the examples use. Not just
// anywhere in the values, where Load Photo From Folder's output_folder can still hold the sample folder's name.
const POSITION = { LoadImage: { image: 0 }, PhotoFinishLoadPhotoFromFolder: { folder: 0 } };

// the widget's value as saved in the workflow, by name where the workflow has names
function savedValue(node, widget) {
  const named = node.widgets_values_named;
  if (named && typeof named === "object" && widget in named) return named[widget];
  const values = node.widgets_values;
  if (Array.isArray(values)) {
    const at = POSITION[node.type]?.[widget];
    return at == null ? undefined : values[at];
  }
  return values && typeof values === "object" ? values[widget] : undefined;
}

async function inInput(name, subfolder) {
  const key = `${subfolder}/${name}`;
  if (present.has(key)) return true;
  const q = `filename=${encodeURIComponent(name)}&subfolder=${encodeURIComponent(subfolder)}&type=input`;
  const r = await api.fetchApi(`/view?${q}`, { method: "HEAD", cache: "no-store", signal: timeout(15000) });
  if (r.ok) present.add(key);
  return r.ok;
}

async function copy(file, subfolder) {
  const path = [PACK, ...file.split("/")].map(encodeURIComponent).join("/");
  const src = await api.fetchApi(`/workflow_templates/${path}`, { signal: timeout(60000) });
  if (!src.ok) throw new Error(`the pack doesn't serve ${file} (HTTP ${src.status})`);
  const body = new FormData();
  body.append("image", new File([await src.blob()], baseName(file)));
  body.append("type", "input");
  if (subfolder) body.append("subfolder", subfolder);
  // no overwrite: ComfyUI keeps an existing file and saves different bytes under a new name
  const up = await api.fetchApi("/upload/image", { method: "POST", body, signal: timeout(60000) });
  if (!up.ok) throw new Error(`upload refused (HTTP ${up.status})`);
  present.add(`${subfolder}/${baseName(file)}`);
}

// Load Image lists the input files ComfyUI had when the page loaded, and the frontend calls a photo that isn't on the
// list a missing media file, even once it's there. Reload the lists before the nodes are built, as the frontend does
// after copying its own templates' inputs.
async function refreshInputLists() {
  try {
    if (app.reloadNodeDefs) await app.reloadNodeDefs();
    else await app.refreshComboInNodes?.();
  } catch (err) {
    console.warn("[PhotoFinish] couldn't refresh the input file lists:", err);
  }
}

// "the sample a.jpg into ComfyUI/input/", "8 sample files into ComfyUI/input/photo_finish_examples/shoebox/"
function describe(files) {
  const byFolder = new Map();
  for (const { name, subfolder } of files) byFolder.set(subfolder, [...(byFolder.get(subfolder) ?? []), name]);
  return [...byFolder].map(([sub, names]) => {
    const what = names.length > 2 ? `${names.length} sample files` : `the sample${names.length > 1 ? "s" : ""} ${names.join(" and ")}`;
    // a zero-width space after each inner slash lets a long path wrap there rather than mid-word
    const path = `ComfyUI/input/${sub ? `${sub}/` : ""}`.replace(/\/(?=.)/g, "/\u200b");
    return `${what} into ${path}`;
  }).join("; ");
}

async function prepareSamples(graph, samples) {
  const copied = [];
  const failed = [];
  const jobs = [];
  const queued = new Set(); // two nodes can load the same photo
  for (const s of samples) {
    const node = (graph.nodes ?? []).find((n) => String(n?.id) === String(s?.nodeId));
    const files = Array.isArray(s?.files) ? s.files.filter(isRelative) : [];
    const subfolder = s?.subfolder ?? "";
    if (!node || !files.length || (subfolder && !isRelative(subfolder))) continue;
    if (!subfolder && files.length > 1) continue; // one widget, one file
    const expected = subfolder || baseName(files[0]);
    if (savedValue(node, s.widget) !== expected) continue; // it loads something else now
    for (const file of files) {
      const entry = { name: baseName(file), subfolder, order: queued.size };
      const key = `${subfolder}/${entry.name}`;
      if (queued.has(key)) continue;
      queued.add(key);
      jobs.push((async () => {
        try {
          if (await inInput(entry.name, subfolder)) return;
          await copy(file, subfolder);
          copied.push(entry);
        } catch (err) {
          console.warn(`[PhotoFinish] couldn't copy the sample ${file} into the input folder:`, err);
          if (!warned.has(key)) failed.push(entry);
          warned.add(key);
        }
      })());
    }
  }
  await Promise.all(jobs);
  for (const list of [copied, failed]) list.sort((a, b) => a.order - b.order); // the example's order, not finishing order
  if (copied.some((f) => !f.subfolder)) await refreshInputLists(); // a folder's files aren't on Load Image's list
  const toast = app.extensionManager?.toast;
  if (copied.length) {
    toast?.add({ severity: "info", summary: "Photo Finish", detail: `Copied ${describe(copied)}.`, life: 5000 });
  }
  if (failed.length) {
    toast?.add({ severity: "warn", summary: "Photo Finish",
      detail: `Couldn't copy ${describe(failed)}. The pack has the photos in examples/media/.`, life: 10000 });
  }
}

app.registerExtension({
  name: "PhotoFinish.Samples",
  // The frontend waits for this before it builds the nodes, so Load Image finds its photo on the first draw.
  async beforeConfigureGraph(graph) {
    const samples = graph?.extra?.[KEY];
    if (!Array.isArray(samples) || !samples.length) return;
    try {
      await prepareSamples(graph, samples);
    } catch (err) {
      console.warn("[PhotoFinish] sample photos:", err);
    }
  },
});
