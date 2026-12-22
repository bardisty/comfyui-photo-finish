// The widget's value is JSON [[x, y] x4], normalized, ordered TL TR BR BL.
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { homography } from "./corner_warp.js";
import { onFailure } from "./run_info.js";

const NODE = "PhotoFinishPerspectiveCorrect";
const FULL = [[0, 0], [1, 0], [1, 1], [0, 1]];
const HIT = 16; // handle hit radius, CSS px
const LOUPE = 130; // loupe diameter, CSS px
const ZOOM = 4;
const CORNER_NAMES = ["top left", "top right", "bottom right", "bottom left"];
const HINT = "Drag the handles onto the print's corners";
const DETECTED = "#ffb74d";
const AUTO_HINTS = {
  waiting: "Auto corners: found when the workflow runs",
  looking: "Looking for the print…",
  found: "Orange: found on the last run",
  fallback: "Nothing found on the last run, so these handles were used",
  willUse: "Orange: the run crops here",
  willFallBack: "Nothing found: the run uses these handles",
};
// Nodes that load one file by name, so the server can look for the print in it before a run.
const FILE_LOADERS = new Set(["LoadImage", "LoadImageOutput"]);
const VIEW = 2048; // long side of the copy the editor draws. Drawing the photo itself takes 70 ms a move at 12 MP
// node property: the source file the handles were placed on, saved with the workflow
const SET_ON = "corner_pin_set_on";
const OTHER_PHOTO = "Corners set on another photo. Drag them or press Reset.";

// ComfyUI's own error red is too dark to read on its dark node, so pick by the theme's text color
function darkTheme() {
  const ctx = document.createElement("canvas").getContext("2d");
  ctx.fillStyle = getComputedStyle(document.documentElement).getPropertyValue("--fg-color").trim() || "#ffffff";
  const hex = String(ctx.fillStyle); // the canvas normalizes any CSS color to #rrggbb
  const sum = [1, 3, 5].reduce((s, i) => s + parseInt(hex.slice(i, i + 2), 16), 0);
  return sum > 382; // light text means a dark theme
}
const errorColor = () => (darkTheme() ? "#ff8a80" : "#c62828");
const warnColor = () => (darkTheme() ? "#ffca28" : "#8a5d00");

function parse(v) {
  try {
    const p = typeof v === "string" && v.trim() ? JSON.parse(v) : FULL;
    if (Array.isArray(p) && p.length === 4 && p.every((q) => q.length === 2 && q.every(Number.isFinite))) {
      return p.map((q) => [q[0], q[1]]);
    }
  } catch {}
  return FULL.map((q) => [...q]);
}

const serialize = (pts) => JSON.stringify(pts.map(([x, y]) => [+x.toFixed(5), +y.toFixed(5)]));

// A line-for-line port of perspective.py, so that the live preview has exactly the size that the server will
// produce. Crop coordinates downstream depend on the two agreeing.

function pyRound(x) { // rounds halves to the even neighbor, like Python's round()
  const r = Math.round(x);
  return Math.abs(x % 1) === 0.5 ? 2 * Math.round(x / 2) : r;
}

function aspectSpec(label) {
  const m = /^(\d+):(\d+)/.exec(label ?? "");
  if (m) return +m[1] / +m[2];
  return /average/.test(label ?? "") ? "edges" : null;
}

function orderCorners(pts) {
  const cx = pts.reduce((s, p) => s + p[0], 0) / 4;
  const cy = pts.reduce((s, p) => s + p[1], 0) / 4;
  const s = [...pts].sort((a, b) => Math.atan2(a[1] - cy, a[0] - cx) - Math.atan2(b[1] - cy, b[0] - cx));
  let tl = 0;
  for (let i = 1; i < 4; i++) if (s[i][0] + s[i][1] < s[tl][0] + s[tl][1]) tl = i;
  return [...s.slice(tl), ...s.slice(0, tl)];
}

const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);

const MIN_TURN = 0.05;

function isConvex(quad) {
  for (let i = 0; i < 4; i++) {
    const [a, b, c] = [quad[(i + 3) % 4], quad[i], quad[(i + 1) % 4]];
    const [e1x, e1y, e2x, e2y] = [b[0] - a[0], b[1] - a[1], c[0] - b[0], c[1] - b[1]];
    const lengths = Math.hypot(e1x, e1y) * Math.hypot(e2x, e2y);
    if (lengths === 0 || (e1x * e2y - e1y * e2x) / lengths < MIN_TURN) return false;
  }
  return true;
}

function recoverAspect(quad, W, H) {
  const cx = W / 2, cy = H / 2;
  const [tl, tr, br, bl] = quad.map((p) => [p[0] - cx, p[1] - cy, 1]);
  const [m1, m2, m3, m4] = [tl, tr, bl, br];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const c14 = cross(m1, m4);
  const k2 = dot(c14, m3) / dot(cross(m2, m4), m3);
  const k3 = dot(c14, m2) / dot(cross(m3, m4), m2);
  const n2 = [0, 1, 2].map((i) => k2 * m2[i] - m1[i]);
  const n3 = [0, 1, 2].map((i) => k3 * m3[i] - m1[i]);
  const affine = Math.sqrt((n2[0] ** 2 + n2[1] ** 2) / Math.max(n3[0] ** 2 + n3[1] ** 2, 1e-12));
  const denom = n2[2] * n3[2];
  const diag = Math.hypot(W, H);
  if (Math.abs(denom) > 1e-9) {
    const f2 = -(n2[0] * n3[0] + n2[1] * n3[1]) / denom;
    if (f2 > 0 && 0.3 * diag < Math.sqrt(f2) && Math.sqrt(f2) < 6 * diag) {
      return Math.sqrt((n2[0] ** 2 + n2[1] ** 2 + f2 * n2[2] ** 2) / (n3[0] ** 2 + n3[1] ** 2 + f2 * n3[2] ** 2));
    }
  }
  return affine;
}

function outputGeometry(corners, W, H, aspectLabel, aspectLabels, margin) {
  const quad = orderCorners(corners).map(([x, y]) => [x * W, y * H]);
  if (!isConvex(quad)) return null; // the server refuses these corners
  const [tl, tr, br, bl] = quad;
  const wEdges = (dist(tl, tr) + dist(bl, br)) / 2;
  const hEdges = (dist(tl, bl) + dist(tr, br)) / 2;
  const spec = aspectSpec(aspectLabel);
  let ratio;
  if (spec === null) {
    ratio = recoverAspect(quad, W, H);
    const longShort = Math.max(ratio, 1 / ratio);
    const stds = aspectLabels.map(aspectSpec).filter((v) => typeof v === "number");
    const std = stds.reduce((best, v) => (Math.abs(Math.log(longShort / v)) < Math.abs(Math.log(longShort / best)) ? v : best), stds[0]);
    if (Math.abs(longShort / std - 1) <= 0.025) ratio = ratio >= 1 ? std : 1 / std;
  } else if (spec === "edges") {
    ratio = wEdges / hEdges;
  } else {
    // Match geometry() even when Math.hypot rounds equal edge lengths differently.
    ratio = wEdges >= hEdges * (1 - 1e-12) ? spec : 1 / spec;
  }
  const area = Math.max(dist(tl, tr), dist(bl, br)) * Math.max(dist(tl, bl), dist(tr, br));
  const w = Math.max(8, pyRound(Math.sqrt(area * ratio) * (1 + 2 * margin)));
  const h = Math.max(8, pyRound(Math.sqrt(area / ratio) * (1 + 2 * margin)));
  return { quad, w, h };
}

// The straightened photo as a JPEG. A worker warps it (js/corner_warp.js): at 24 MP that takes about a second, which
// used to freeze the page after every edit.
async function renderPreview(file, geo, margin) {
  const worker = new Worker(new URL("./corner_warp.js", import.meta.url), { type: "module" });
  try {
    return await new Promise((resolve, reject) => {
      worker.onmessage = ({ data }) => (data.blob ? resolve(data.blob) : reject(new Error(data.error)));
      worker.onerror = (e) => reject(new Error(e.message || "the preview's worker didn't start"));
      worker.postMessage({ file, geo, margin });
    });
  } finally {
    worker.terminate();
  }
}

// The frontend's node-output store, which the core crop widget reads its image from
function outputStore() {
  const el = document.querySelector("#vue-app") ?? [...document.body.children].find((e) => e.__vue_app__);
  return el?.__vue_app__?.config?.globalProperties?.$pinia?._s?.get("nodeOutput") ?? null;
}

function sourceNode(node) {
  const slot = node.inputs?.findIndex((i) => i.name === "image") ?? -1;
  return slot >= 0 ? node.getInputNode?.(slot) : null;
}

// the file a source such as Load Image loads; each auto run reports the one it used, read from its prompt
const fileWidget = (src) => src?.widgets?.find((x) => x.name === "image" && typeof x.value === "string" && x.value);

// the copy of its image that the last run sent back, for a source the editor can't show by itself
function runSourceUrl(node) {
  const own = app.nodeOutputs?.[String(node.id)]?.corner_pin_source?.[0];
  return own ? api.apiURL(`/view?filename=${encodeURIComponent(own.filename)}&type=${own.type ?? "temp"}&subfolder=${encodeURIComponent(own.subfolder ?? "")}`) : null;
}

function sourceUrl(node) {
  const src = sourceNode(node);
  if (!src) return null;
  // Load Image can show a 1024 px thumbnail in imgs. The editor needs the selected file
  // at its original size both to match the detected corners and to render the preview.
  const w = fileWidget(src);
  if (src.type !== "LoadImage" || !w) {
    if (src.imgs?.[0]?.src) return src.imgs[0].src;
    const out = app.nodeOutputs?.[String(src.id)]?.images?.[0];
    if (out) {
      return api.apiURL(`/view?filename=${encodeURIComponent(out.filename)}&type=${out.type}&subfolder=${encodeURIComponent(out.subfolder ?? "")}`);
    }
  }
  if (w) {
    let name = w.value.replace(/\s*\[(input|output|temp)\]$/, "");
    const type = (w.value.match(/\[(input|output|temp)\]$/) ?? [, "input"])[1];
    let subfolder = "";
    name = name.replace(/\\/g, "/");
    const cut = name.lastIndexOf("/");
    if (cut >= 0) {
      subfolder = name.slice(0, cut);
      name = name.slice(cut + 1);
    }
    return api.apiURL(`/view?filename=${encodeURIComponent(name)}&type=${type}&subfolder=${encodeURIComponent(subfolder)}`);
  }
  return runSourceUrl(node);
}

function createEditor(node, inputName) {
  let pts = FULL.map((q) => [...q]);
  let img = null; // the photo, decoded, for the magnifier
  let view = null; // a smaller copy, for the editor
  let file = null; // the photo as it was downloaded, for the preview
  let url = null;
  let imgUrl = null; // the source img was loaded from: until it matches url, the new source is still loading
  let drag = -1;
  let hover = -1;
  let sel = 0;
  let loupeAt = null;
  let missing = false;
  let focused = false;
  let keyMode = false;
  let pointerAt = 0;
  let layout = { x: 0, y: 0, w: 1, h: 1 };
  // the last auto run's result (corners null when it fell back). It's drawn, never written to the widget: the saved corners stay the fallback, and a
  // batch's next photo can't inherit it
  let detected = null;
  let looked = null; // what the server found in this photo before a run, as {key, mode, corners, size, reason, confidence}
  let asked = null; // the photo and mode it was last asked about
  let showingRunSource = false; // the picture is the copy the run sent back, so it's the one the run used
  // whether the run found its corners on the picture shown: not on the previous one while a new source loads, nor on
  // another file picked in Load Image since: a new editor, after a workflow switch, gets the last run's result back
  // whatever file is loaded now. A run that names no file (its source isn't a file name in the prompt) is checked by
  // size alone
  const ranOn = (run) => !!img && imgUrl === url && run.size?.[0] === img.width && run.size?.[1] === img.height
    && (showingRunSource || run.file == null || run.file === fileWidget(sourceNode(node))?.value);
  const autoState = () => {
    const mode = node.widgets?.find((w) => w.name === "corners_mode")?.value;
    if (typeof mode !== "string" || mode === "manual") return null;
    if (detected?.mode === mode && ranOn(detected)) {
      return detected.corners ? { state: "found", mode, corners: detected.corners } : { state: "fallback", mode };
    }
    const key = `${mode}|${url}`;
    if (looked?.key === key && ranOn(looked)) {
      return looked.corners ? { state: "willUse", mode, corners: looked.corners } : { state: "willFallBack", mode };
    }
    return { state: asked === key && !looked ? "looking" : "waiting", mode };
  };
  // The corners stay put when Load Image picks another photo, also from the Parameters panel, where the editor isn't
  // shown: a re-scan with the same framing keeps them. So the editor records the file they were placed on and says
  // so when manual corners meet another file.
  // A source that isn't a file, or a workflow saved without the record, gets no warning.
  const sourceFile = () => fileWidget(sourceNode(node))?.value ?? null;
  const markSetOn = () => {
    node.properties ??= {};
    const file = sourceFile();
    if (file) node.properties[SET_ON] = file;
    else delete node.properties[SET_ON];
  };
  const setOnOther = () => {
    const mode = node.widgets?.find((w) => w.name === "corners_mode")?.value;
    const saved = node.properties?.[SET_ON];
    const file = sourceFile();
    return (mode == null || mode === "manual") && !!saved && !!file && saved !== file && serialize(pts) !== serialize(FULL);
  };

  const root = document.createElement("div");
  root.style.cssText = "display:flex;flex-direction:column;gap:4px;width:100%;height:100%;min-height:260px;";
  const box = document.createElement("div");
  box.style.cssText = "position:relative;flex:1;min-height:220px;background:#141414;border-radius:6px;overflow:hidden;touch-action:none;";
  const canvas = document.createElement("canvas");
  canvas.style.cssText = "position:absolute;inset:0;width:100%;height:100%;cursor:crosshair;outline:none;";
  canvas.tabIndex = 0;
  canvas.setAttribute("role", "application");
  canvas.setAttribute("aria-label", "Corner pin editor. Keys 1 to 4 pick a corner, arrow keys move it, Shift moves it faster.");
  const msg = document.createElement("div");
  msg.style.cssText = "position:absolute;inset:0;display:flex;align-items:center;justify-content:center;padding:16px;text-align:center;color:#999;font:12px sans-serif;pointer-events:none;";
  msg.textContent = "Connect a Load Image node to place the corners.";
  box.append(canvas, msg);
  const bar = document.createElement("div");
  // theme colors, so the bar reads on ComfyUI's light theme too
  bar.style.cssText = "display:flex;align-items:center;justify-content:space-between;gap:8px;font:11px sans-serif;color:var(--descrip-text, #999);";
  const hint = document.createElement("span");
  hint.textContent = HINT;
  hint.title = HINT;
  // one line, so a longer hint never changes the editor's height under the pointer
  hint.style.cssText = "flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;";
  const reset = document.createElement("button");
  reset.textContent = "Reset";
  reset.title = "Put the handles back on the frame corners";
  const adopt = document.createElement("button");
  adopt.textContent = "Use these corners";
  adopt.title = "Set corners_mode to manual and move the handles to the corners that were found, so you can adjust one";
  reset.style.cssText = adopt.style.cssText = "flex:none;padding:2px 10px;font:11px sans-serif;color:var(--input-text, #ddd);background:var(--comfy-input-bg, #2a2a2a);border:1px solid var(--border-color, #555);border-radius:4px;cursor:pointer;";
  adopt.style.display = "none";
  bar.append(hint, adopt, reset);
  const report = document.createElement("div");
  // three lines reserved from the start, so the editor doesn't shrink when the first report arrives
  report.style.cssText = "font:10px monospace;line-height:1.35;color:var(--descrip-text, #999);white-space:pre-wrap;"
    + "overflow:hidden;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;height:4.05em;flex:none;";
  root.append(box, bar, report);
  let failure = null; // why the last run stopped at this node
  onFailure(node, (reason) => { failure = reason; });

  const commit = () => {
    widget.callback?.(widget.value);
    node.setDirtyCanvas?.(true, true);
    app.graph?.setDirtyCanvas?.(true, true);
  };

  function draw() {
    const dpr = window.devicePixelRatio || 1;
    const cw = box.clientWidth, ch = box.clientHeight;
    if (!cw || !ch) return;
    if (canvas.width !== Math.round(cw * dpr) || canvas.height !== Math.round(ch * dpr)) {
      canvas.width = Math.round(cw * dpr);
      canvas.height = Math.round(ch * dpr);
    }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, cw, ch);
    msg.style.display = img ? "none" : "flex";
    // Only for a file: manual corners stay put, so in a batch they would crop every photo after this one.
    adopt.style.display = sourceFile() && autoState()?.corners ? "" : "none";
    if (!img) {
      const slot = node.inputs?.findIndex((i) => i.name === "image") ?? -1;
      const linked = slot >= 0 && !!node.isInputConnected?.(slot);
      const fromLoad = node.getInputNode?.(slot)?.type === "LoadImage";
      msg.textContent = missing ? (fromLoad ? "Load Image's file isn't in ComfyUI/input: pick or upload the photo there."
                                            : "The photo couldn't be loaded. Run the workflow again to bring it in.")
        : linked ? "Run the workflow once to bring in the image, or connect a Load Image node directly to see it now."
        : "Connect a Load Image node to place the corners.";
      hint.textContent = HINT;
      hint.style.color = "";
      hint.title = HINT;
      return;
    }

    const pad = 12;
    const s = Math.min((cw - 2 * pad) / img.width, (ch - 2 * pad) / img.height);
    layout = { w: img.width * s, h: img.height * s };
    layout.x = (cw - layout.w) / 2;
    layout.y = (ch - layout.h) / 2;
    ctx.drawImage(view, layout.x, layout.y, layout.w, layout.h);

    const toCanvas = ([x, y]) => [layout.x + x * layout.w, layout.y + y * layout.h];
    const P = pts.map(toCanvas);
    const valid = isConvex(orderCorners(pts).map(([x, y]) => [x * img.width, y * img.height]));
    // the outline, shade and grid follow the corners in TL TR BR BL order, as the server reads them, so handles that
    // were dragged past each other (or saved that way) don't draw a bowtie; the handles stay where they are
    const Q = valid ? orderCorners(P) : P;
    const auto = autoState();
    const D = auto?.corners?.map(toCanvas); // the found quad: shade and grid follow what the run used
    const S = D ?? Q;
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, 0, cw, ch);
    ctx.moveTo(...S[0]);
    for (let i = 3; i >= 0; i--) ctx.lineTo(...S[i]);
    ctx.closePath();
    ctx.fillStyle = "rgba(0,0,0,0.45)";
    ctx.fill("evenodd");
    ctx.restore();

    // red, and no grid (the mapping folds over itself), when the server would refuse these corners
    const other = valid && !(focused && keyMode) && setOnOther();
    hint.textContent = !valid ? "These corners can't outline a print: put each handle on its own corner"
      : focused && keyMode ? `Arrow keys move the ${CORNER_NAMES[sel]} corner (Shift: faster); 1 to 4 pick a corner`
      : other ? OTHER_PHOTO : auto ? AUTO_HINTS[auto.state] : HINT;
    hint.style.color = !valid ? errorColor() : other ? warnColor() : "";
    hint.title = hint.textContent; // the full text, when the line is cut short
    const H = D ? homography(D) : valid ? homography(Q) : null;
    if (H) {
      ctx.strokeStyle = "rgba(255,255,255,0.35)";
      ctx.lineWidth = 1;
      for (const t of [1 / 3, 2 / 3]) {
        ctx.beginPath(); ctx.moveTo(...H(t, 0)); ctx.lineTo(...H(t, 1)); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(...H(0, t)); ctx.lineTo(...H(1, t)); ctx.stroke();
      }
    }
    // a dark line under the light one, so the outline shows on any photo; the handles' outline is dashed while a
    // found quad is in use, since they're only the fallback then
    const outline = (quad, color, dash) => {
      for (const [c, width] of [["rgba(0,0,0,0.7)", 3], [color, 1.5]]) {
        ctx.beginPath();
        ctx.moveTo(...quad[0]);
        for (let i = 1; i < 4; i++) ctx.lineTo(...quad[i]);
        ctx.closePath();
        ctx.setLineDash(dash);
        ctx.strokeStyle = c;
        ctx.lineWidth = width;
        ctx.stroke();
      }
      ctx.setLineDash([]);
    };
    outline(Q, valid ? "#4fc3f7" : "#ef5350", D ? [4, 4] : []);
    if (D) {
      outline(D, DETECTED, []);
      ctx.font = "11px sans-serif";
      const at = [Math.max(4, D[0][0] + 4), Math.max(12, D[0][1] - 5)];
      ctx.strokeStyle = "rgba(0,0,0,0.8)"; // dark under the orange, like the outline, so it reads on a white lid
      ctx.lineWidth = 3;
      ctx.lineJoin = "round";
      ctx.strokeText("detected", ...at);
      ctx.fillStyle = DETECTED;
      ctx.fillText("detected", ...at);
    }
    P.forEach(([x, y], i) => {
      ctx.beginPath();
      const picked = i === drag || (focused && i === sel);
      ctx.arc(x, y, picked || i === hover ? 8 : 6, 0, Math.PI * 2);
      ctx.fillStyle = picked ? "#4fc3f7" : "rgba(255,255,255,0.9)";
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.strokeStyle = "rgba(0,0,0,0.8)";
      ctx.stroke();
    });

    if (drag >= 0) drawLoupe(ctx, P[drag], pts[drag], cw, ch);
  }

  function drawLoupe(ctx, [px, py], [nx, ny], cw, ch) {
    // the corner farthest from the handle when the drag started; it moves only if the handle comes close to it,
    // so it doesn't hop across the editor each time the handle crosses the middle
    const r = LOUPE / 2;
    const far = () => [px < cw / 2 ? cw - LOUPE - 8 : 8, py < ch / 2 ? ch - LOUPE - 8 : 8];
    if (!loupeAt || Math.hypot(px - (loupeAt[0] + r), py - (loupeAt[1] + r)) < r + 16) loupeAt = far();
    const [lx, ly] = loupeAt;
    const srcSize = (LOUPE / ZOOM) / layout.w * img.width;
    ctx.save();
    ctx.beginPath();
    ctx.arc(lx + r, ly + r, r, 0, Math.PI * 2);
    ctx.clip();
    ctx.fillStyle = "#000";
    ctx.fillRect(lx, ly, LOUPE, LOUPE);
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(img, nx * img.width - srcSize / 2, ny * img.height - srcSize / 2, srcSize, srcSize,
      lx, ly, LOUPE, LOUPE);
    ctx.strokeStyle = "#4fc3f7";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(lx + r, ly); ctx.lineTo(lx + r, ly + LOUPE);
    ctx.moveTo(lx, ly + r); ctx.lineTo(lx + LOUPE, ly + r);
    ctx.stroke();
    ctx.restore();
    ctx.beginPath();
    ctx.arc(lx + r, ly + r, r, 0, Math.PI * 2);
    ctx.strokeStyle = "rgba(255,255,255,0.8)";
    ctx.lineWidth = 2;
    ctx.stroke();
  }

  const local = (e) => {
    const r = canvas.getBoundingClientRect();
    // maps client px to canvas CSS px, since the node may be zoomed
    return [(e.clientX - r.left) * (box.clientWidth / r.width), (e.clientY - r.top) * (box.clientHeight / r.height)];
  };
  const nearest = ([mx, my]) => {
    let best = -1, bd = HIT;
    pts.forEach(([x, y], i) => {
      const d = Math.hypot(layout.x + x * layout.w - mx, layout.y + y * layout.h - my);
      if (d < bd) { bd = d; best = i; }
    });
    return best;
  };
  const stop = (e) => { e.stopPropagation(); e.preventDefault(); };
  // handles moved past each other: put them back in TL TR BR BL order, so the corner names match, keeping the moved
  // handle selected
  const reorder = (moved) => {
    const ordered = orderCorners(pts);
    if (!isConvex(ordered.map(([x, y]) => [x * img.width, y * img.height]))) return;
    pts = ordered;
    sel = pts.indexOf(moved);
  };

  canvas.addEventListener("pointerdown", (e) => {
    if (!img || e.button !== 0) return;
    const i = nearest(local(e));
    if (i < 0) return;
    stop(e);
    drag = i;
    sel = i;
    loupeAt = null;
    canvas.style.cursor = "grabbing";
    canvas.focus({ preventScroll: true });
    try { canvas.setPointerCapture(e.pointerId); } catch {}
    draw();
  });
  canvas.addEventListener("pointermove", (e) => {
    if (!img) return;
    const m = local(e);
    if (drag >= 0) {
      stop(e);
      pts[drag] = [
        Math.min(1, Math.max(0, (m[0] - layout.x) / layout.w)),
        Math.min(1, Math.max(0, (m[1] - layout.y) / layout.h)),
      ];
      draw();
      return;
    }
    const h = nearest(m);
    if (h !== hover) { hover = h; canvas.style.cursor = h >= 0 ? "grab" : "crosshair"; draw(); }
  });
  const end = (e) => {
    if (drag < 0) return;
    stop(e);
    reorder(pts[drag]);
    drag = -1;
    hover = nearest(local(e));
    canvas.style.cursor = hover >= 0 ? "grab" : "crosshair";
    markSetOn();
    draw();
    commit();
  };
  canvas.addEventListener("pointerup", end);
  canvas.addEventListener("pointercancel", end);
  // keep the graph from starting a node drag when a handle is grabbed
  canvas.addEventListener("mousedown", (e) => { if (nearest(local(e)) >= 0) e.stopPropagation(); });
  let keyCommit = null;
  canvas.addEventListener("focus", () => { focused = true; keyMode = performance.now() - pointerAt > 300; draw(); });
  canvas.addEventListener("pointerdown", () => { pointerAt = performance.now(); keyMode = false; }, true);
  canvas.addEventListener("blur", () => { focused = false; draw(); });
  canvas.addEventListener("keydown", (e) => {
    if (!keyMode && /^([1-4]|Arrow)/.test(e.key)) keyMode = true;
    if (!img) return;
    if (/^[1-4]$/.test(e.key)) { sel = +e.key - 1; stop(e); draw(); return; }
    const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
    if (!step) return;
    stop(e);
    const k = e.shiftKey ? 10 : 1;
    pts[sel] = [
      Math.min(1, Math.max(0, pts[sel][0] + (step[0] * k) / layout.w)),
      Math.min(1, Math.max(0, pts[sel][1] + (step[1] * k) / layout.h)),
    ];
    draw();
    clearTimeout(keyCommit);
    keyCommit = setTimeout(() => { reorder(pts[sel]); markSetOn(); draw(); commit(); }, 250);
  });
  for (const b of [adopt, reset]) b.addEventListener("pointerdown", (e) => e.stopPropagation());
  adopt.addEventListener("click", (e) => {
    e.stopPropagation();
    const found = autoState()?.corners;
    const mode = node.widgets?.find((w) => w.name === "corners_mode");
    if (!found || !mode) return;
    const graph = node.graph ?? app.graph;
    graph.beforeChange?.(); // one step for undo, mode and corners together
    pts = found.map((q) => [...q]);
    mode.value = "manual";
    mode.callback?.(mode.value);
    markSetOn();
    commit();
    graph.afterChange?.();
    draw();
  });
  reset.addEventListener("click", (e) => {
    e.stopPropagation();
    pts = FULL.map((q) => [...q]);
    markSetOn();
    draw();
    commit();
  });

  const widget = node.addDOMWidget(inputName, "PHOTOFINISH_CORNER_PIN", root, {
    getValue: () => serialize(pts),
    setValue: (v) => { pts = parse(v); draw(); },
    getMinHeight: () => 340,
    hideOnZoom: false,
    // stay on the node: the properties panel would otherwise take the editor and leave the node half width
    hideInPanel: true,
    surfaces: { canvas: "shown", vueNode: "shown", panel: "never" },
  });

  // The rectified image is published as this node's output (uploaded to temp/, like Load Image's
  // file), so it shows under the editor, and on a crop node downstream, before anything runs.
  const token = Math.random().toString(36).slice(2, 8);
  let previewSig = null;
  let previewFile = null;
  let inFlight = false;
  let rev = 0; // a new file name per render, or the frontend keeps showing its cached copy
  // a server restart empties temp/: upload the preview again
  const onReconnect = () => { previewSig = null; };
  api.addEventListener("reconnected", onReconnect);
  // the classic canvas only draws the new preview once it's marked dirty after the image has loaded
  const redraw = () => {
    for (const ms of [0, 150, 600]) setTimeout(() => { node.setDirtyCanvas?.(true, true); app.graph?.setDirtyCanvas?.(true, true); }, ms);
  };
  // only publish onto this node while it's in the graph on screen: a workflow switch during a render would otherwise
  // put the preview on the node with the same id in the other workflow
  let removed = false;
  const onScreen = () => !removed && !!node.graph && (app.canvas?.graph ?? app.graph)?.getNodeById?.(node.id) === node;
  function clearPreview() {
    previewSig = null;
    previewFile = null;
    if (!onScreen()) return;
    outputStore()?.setNodeOutputImages?.(node, []);
    node.imgs = null;
    redraw();
  }
  async function syncPreview() {
    const store = outputStore();
    // while a new source loads, img is still the old picture: a preview now would show it under the new source
    if (!store || !img || imgUrl !== url || drag >= 0 || inFlight || !onScreen()) return;
    const aspectW = node.widgets?.find((w) => w.name === "aspect_ratio");
    const marginW = node.widgets?.find((w) => w.name === "margin");
    const margin = Number(marginW?.value) || 0;
    // in an auto mode, nothing until the corners are known: a preview of the handles could be the wrong crop
    const auto = autoState();
    if (auto?.state === "waiting" || auto?.state === "looking") {
      if (previewSig !== "auto") { clearPreview(); previewSig = "auto"; }
      return;
    }
    const corners = JSON.parse(serialize(auto?.corners ?? pts)); // the exact values that the server will get
    const sig = `${url}|${JSON.stringify(corners)}|${aspectW?.value}|${margin}`;
    if (sig === previewSig) {
      const cur = store.getNodeOutputs?.(node)?.images?.[0];
      if (previewFile && cur?.filename !== previewFile.filename) { store.setNodeOutputImages(node, [previewFile]); redraw(); }
      return;
    }
    inFlight = true;
    try {
      const labels = aspectW?.options?.values ?? [];
      const geo = outputGeometry(corners, img.width, img.height, aspectW?.value, labels, margin);
      if (!geo) return; // the outline is drawn red until the handles outline a print again
      previewSig = sig; // also if it fails: the same edit wouldn't do better a moment later
      previewFile = null;
      const blob = await renderPreview(file, geo, margin);
      const body = new FormData();
      body.append("image", new File([blob], `cornerpin_${token}_${node.id}_${++rev}.jpg`, { type: "image/jpeg" }));
      body.append("type", "temp");
      body.append("subfolder", "photofinish");
      body.append("overwrite", "true");
      const resp = await api.fetchApi("/upload/image", { method: "POST", body });
      if (resp.status !== 200) return;
      const f = await resp.json();
      const uploaded = { filename: f.name, subfolder: f.subfolder ?? "photofinish", type: "temp" };
      await new Promise((done) => {   // load it first, so the node shows it as soon as it's published
        const im = new Image();
        im.onload = im.onerror = done;
        im.src = api.apiURL(`/view?filename=${encodeURIComponent(uploaded.filename)}&type=temp&subfolder=${encodeURIComponent(uploaded.subfolder)}`);
      });
      if (previewSig !== sig) return; // another photo or mode, or a restarted server, since
      previewFile = uploaded;
      if (!onScreen()) return; // switched away while it rendered: the next tick on screen publishes it
      store.setNodeOutputImages(node, [previewFile]);
      redraw();
    } finally {
      inFlight = false;
    }
  }

  // Both copies come from the downloaded file: decoding and shrinking that happens off the page's thread.
  async function load(from) {
    const response = await fetch(from);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const blob = await response.blob();
    const full = await createImageBitmap(blob);
    const { width, height } = full;
    const small = VIEW / Math.max(width, height);
    const copy = small < 1 ? await createImageBitmap(blob, { resizeWidth: Math.round(width * small),
      resizeHeight: Math.round(height * small), resizeQuality: "high" }) : full;
    return { img: full, view: copy, file: blob };
  }
  function show(next, from = null) {
    img?.close();
    view?.close(); // the same bitmap for a small photo: closing it twice is fine
    ({ img, view, file } = next ?? { img: null, view: null, file: null });
    imgUrl = from;
  }

  // Where an auto mode will crop, before the run: ask the server, which looks the way the run does. A server that can't
  // say (an older one, or a file it can't open) leaves it to the run.
  async function lookForCorners() {
    if (autoState()?.state !== "waiting" || !img || imgUrl !== url || !onScreen()) return;
    const src = sourceNode(node), image = fileWidget(src)?.value;
    const mode = node.widgets.find((w) => w.name === "corners_mode").value;
    const key = `${mode}|${url}`;
    if (!FILE_LOADERS.has(src?.type) || !image || asked === key) return;
    asked = key;
    looked = null;
    const response = await api.fetchApi(`/photo_finish/find_corners?${new URLSearchParams({ image, mode })}`);
    const found = response.ok ? await response.json() : {};
    if (asked === key) looked = { key, mode, ...found };
  }

  let lastState = null;
  const timer = setInterval(() => {
    if (!box.isConnected && !node.graph) { clearInterval(timer); return; }
    const u = sourceUrl(node);
    if (u !== url) {
      url = u;
      missing = false;
      if (!u) { show(null); clearPreview(); draw(); return; }
      load(u).then((next) => {
        if (url !== u) { next.img.close(); next.view.close(); return; } // another photo since
        show(next, u);
        draw();
      }, () => {
        if (url === u) { show(null); missing = true; clearPreview(); draw(); }
      });
      return;
    }
    detected = app.nodeOutputs?.[String(node.id)]?.corner_pin_detected?.[0] ?? null;
    showingRunSource = !!url && url === runSourceUrl(node);
    const state = JSON.stringify([autoState(), setOnOther()]);
    if (state !== lastState) { lastState = state; draw(); }
    // before a run, what the server found in this photo, not the last run's report on another one
    const early = { willUse: () => `auto: ${looked.reason} (confidence ${looked.confidence.toFixed(2)})`,
                    willFallBack: () => `auto: ${looked.reason}` }[autoState()?.state]?.();
    const text = failure ?? (!img ? "" : early ?? [app.nodeOutputs?.[String(node.id)]?.text ?? []].flat().join("\n"));
    if (report.textContent !== text) {
      report.textContent = text;
      report.title = text;
      report.style.color = failure ? errorColor() : "var(--descrip-text, #999)";
    }
    lookForCorners().catch((err) => console.warn("[PhotoFinish] looking for the print:", err));
    syncPreview().catch((err) => console.warn("[PhotoFinish] corner pin preview:", err));
  }, 400);
  new ResizeObserver(draw).observe(box);
  const themeWatch = new MutationObserver(() => draw());
  themeWatch.observe(document.documentElement, { attributes: true, attributeFilter: ["style", "class"] });
  const onRemoved = node.onRemoved;
  node.onRemoved = function () {
    removed = true;
    show(null);
    themeWatch.disconnect();
    clearInterval(timer);
    api.removeEventListener("reconnected", onReconnect);
    return onRemoved?.apply(this, arguments);
  };
  return widget;
}

// API JSON imports create fresh nodes and then apply only the supplied inputs, without
// calling onConfigure. Start those nodes in manual mode until an explicit mode arrives.
let loadingGraph = false;
function useManualCorners(node) {
  const mode = node.widgets?.find((w) => w.name === "corners_mode");
  if (mode) mode.value = "manual";
}

app.registerExtension({
  name: "PhotoFinish.CornerPin",
  beforeLoadGraph() { loadingGraph = true; },
  afterLoadGraph() { loadingGraph = false; },
  onGraphLoadError() { loadingGraph = false; },
  // The server declares corners as a plain string, so a page without this script still shows the corners as text,
  // with every widget in its slot. With the script, the string becomes the draggable editor.
  beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData?.name !== NODE) return;
    const spec = nodeData.input?.required?.corners;
    if (spec) spec[0] = "PHOTOFINISH_CORNER_PIN";
    // Older workflows and pasted nodes saved just corners, aspect_ratio and margin.
    const onConfigure = nodeType.prototype.onConfigure;
    nodeType.prototype.onConfigure = function (data) {
      const result = onConfigure?.apply(this, arguments);
      const values = data?.widgets_values;
      const mode = data?.widgets_values_named?.corners_mode
        ?? (Array.isArray(values) ? values[3] : values?.corners_mode);
      if (mode == null) useManualCorners(this);
      return result;
    };
  },
  getCustomWidgets() {
    return {
      PHOTOFINISH_CORNER_PIN(node, inputName) {
        return { widget: createEditor(node, inputName) };
      },
    };
  },
  nodeCreated(node) {
    if (node.constructor?.comfyClass !== NODE) return;
    if (loadingGraph) useManualCorners(node);
    // tall enough for the four output rows, the editor and the straightened preview under it, so the preview arriving
    // doesn't squash the editor
    const [w, h] = node.size;
    node.setSize([Math.max(w, 380), Math.max(h, 800)]);
  },
});
