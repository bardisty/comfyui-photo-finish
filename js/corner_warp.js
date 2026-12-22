// The corner editor's warp. js/corner_pin.js imports the mapping from here and runs this file as a worker for the
// straightened preview: {file, geo: {quad, w, h}, margin} in, {blob} or {error} out. ComfyUI also loads it as a script of its own,
// like every file in js/, where it does nothing.

export function homography(quad) {
  const src = [[0, 0], [1, 0], [1, 1], [0, 1]];
  const A = [];
  src.forEach(([x, y], i) => {
    const [u, v] = quad[i];
    A.push([x, y, 1, 0, 0, 0, -u * x, -u * y, u]);
    A.push([0, 0, 0, x, y, 1, -v * x, -v * y, v]);
  });
  for (let c = 0; c < 8; c++) {
    let p = c;
    for (let r = c + 1; r < 8; r++) if (Math.abs(A[r][c]) > Math.abs(A[p][c])) p = r;
    [A[c], A[p]] = [A[p], A[c]];
    if (Math.abs(A[c][c]) < 1e-12) return null;
    for (let r = 0; r < 8; r++) {
      if (r === c) continue;
      const f = A[r][c] / A[c][c];
      for (let k = c; k < 9; k++) A[r][k] -= f * A[c][k];
    }
  }
  const h = A.map((row, i) => row[8] / row[i]);
  return (x, y) => {
    const w = h[6] * x + h[7] * y + 1;
    return [(h[0] * x + h[1] * y + h[2]) / w, (h[3] * x + h[4] * y + h[5]) / w];
  };
}

function warp(img, geo, margin) {
  const W = img.width, H = img.height;
  const sctx = new OffscreenCanvas(W, H).getContext("2d", { willReadFrequently: true });
  sctx.drawImage(img, 0, 0);
  const sd = sctx.getImageData(0, 0, W, H).data;
  const map = homography(geo.quad); // outputGeometry has refused the corners that have none
  const out = new OffscreenCanvas(geo.w, geo.h);
  const octx = out.getContext("2d");
  const od = octx.createImageData(geo.w, geo.h);
  const d = od.data;
  const span = 1 + 2 * margin;
  for (let j = 0; j < geo.h; j++) {
    const v = (j + 0.5) / geo.h * span - margin;
    for (let i = 0; i < geo.w; i++) {
      const u = (i + 0.5) / geo.w * span - margin;
      let [x, y] = map(u, v);
      x = Math.min(W - 1, Math.max(0, x - 0.5));
      y = Math.min(H - 1, Math.max(0, y - 0.5));
      const x0 = x | 0, y0 = y | 0, x1 = Math.min(W - 1, x0 + 1), y1 = Math.min(H - 1, y0 + 1);
      const fx = x - x0, fy = y - y0;
      const a = (y0 * W + x0) * 4, b = (y0 * W + x1) * 4, c = (y1 * W + x0) * 4, e = (y1 * W + x1) * 4;
      const o = (j * geo.w + i) * 4;
      for (let k = 0; k < 3; k++) {
        const top = sd[a + k] + (sd[b + k] - sd[a + k]) * fx;
        const bot = sd[c + k] + (sd[e + k] - sd[c + k]) * fx;
        d[o + k] = top + (bot - top) * fy;
      }
      d[o + 3] = 255;
    }
  }
  octx.putImageData(od, 0, 0);
  return out;
}

if (typeof document === "undefined") {
  onmessage = async ({ data: { file, geo, margin } }) => {
    try {
      const out = warp(await createImageBitmap(file), geo, margin);
      postMessage({ blob: await out.convertToBlob({ type: "image/jpeg", quality: 0.9 }) });
    } catch (err) {
      postMessage({ error: String(err) }); // the page doesn't hear about a rejection in here otherwise
    }
  };
}
