"""Corner-pin perspective correction. Pure torch, no ComfyUI imports. Corners are normalized (0..1) image coordinates,
as js/corner_pin.js stores them."""
import json
import math

import torch
import torch.nn.functional as F

# label -> long/short ratio; orientation follows the corners
ASPECTS = {
    "auto (recover from perspective)": None,
    "auto (average edge lengths)": "edges",
    "1:1 (square)": 1.0,
    "5:4 (4x5, 8x10)": 5 / 4,
    "4:3": 4 / 3,
    "7:5 (5x7)": 7 / 5,
    "10:7 (3.5x5)": 10 / 7,
    "3:2 (4x6)": 3 / 2,
}

FULL = [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]]


def _coord(v):
    # what js/corner_pin.js accepts: finite JSON numbers only, no strings or booleans
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValueError
    return float(v)


def parse_corners(text):
    """JSON [[x, y] x4] in 0..1 -> list ordered TL, TR, BR, BL. Empty or invalid -> full frame, as in the editor."""
    try:
        pts = json.loads(text) if text and text.strip() else FULL
        if not isinstance(pts, list) or len(pts) != 4 or not all(isinstance(p, list) and len(p) == 2 for p in pts):
            raise ValueError
        pts = [[_coord(p[0]), _coord(p[1])] for p in pts]
    except (ValueError, TypeError, OverflowError):
        pts = FULL
    return order_corners(pts)


def order_corners(pts):
    cx = sum(p[0] for p in pts) / 4
    cy = sum(p[1] for p in pts) / 4
    pts = sorted(pts, key=lambda p: math.atan2(p[1] - cy, p[0] - cx))  # clockwise in image coords
    tl = min(range(4), key=lambda i: pts[i][0] + pts[i][1])
    return pts[tl:] + pts[:tl]


def homography(src, dst):
    """3x3 H with dst ~ H @ src for 4 point pairs (float64)."""
    A, b = [], []
    for (x, y), (u, v) in zip(src, dst):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        b += [u, v]
    h = torch.linalg.solve(torch.tensor(A, dtype=torch.float64), torch.tensor(b, dtype=torch.float64))
    return torch.cat([h, torch.ones(1, dtype=torch.float64)]).view(3, 3)


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


# the sine of each turn along the outline must be at least this: rules out corners on top of each other,
# three in a line and spikes, which would otherwise crash or warp the image into nonsense
MIN_TURN = 0.05


def is_convex(quad):
    """True when quad (TL TR BR BL, pixels) turns clockwise at every corner by a clear angle."""
    for i in range(4):
        a, b, c = quad[i - 1], quad[i], quad[(i + 1) % 4]
        e1x, e1y, e2x, e2y = b[0] - a[0], b[1] - a[1], c[0] - b[0], c[1] - b[1]
        lengths = math.hypot(e1x, e1y) * math.hypot(e2x, e2y)
        if lengths == 0 or (e1x * e2y - e1y * e2x) / lengths < MIN_TURN:
            return False
    return True


def recover_aspect(quad, width, height):
    """Width/height of the real rectangle photographed as `quad` (pixel coords, TL TR BR BL).

    Zhang & He, "Whiteboard scanning and image enhancement" (2007): assume square pixels and
    the principal point at the image center, solve for the focal length, then measure the
    rectangle's sides in 3D. Falls back to the affine estimate when the view is nearly
    head-on (focal length unobservable) or the solution is implausible.
    Returns (ratio, method).
    """
    cx, cy = width / 2, height / 2
    tl, tr, br, bl = [(p[0] - cx, p[1] - cy, 1.0) for p in quad]
    m1, m2, m3, m4 = tl, tr, bl, br  # paper's order: (0,0) (w,0) (0,h) (w,h)

    def cross(a, b):
        return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])

    def dot(a, b):
        return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]

    c14 = cross(m1, m4)
    k2 = dot(c14, m3) / dot(cross(m2, m4), m3)
    k3 = dot(c14, m2) / dot(cross(m3, m4), m2)
    n2 = [k2 * m2[i] - m1[i] for i in range(3)]
    n3 = [k3 * m3[i] - m1[i] for i in range(3)]

    affine = math.sqrt((n2[0] ** 2 + n2[1] ** 2) / max(n3[0] ** 2 + n3[1] ** 2, 1e-12))
    denom = n2[2] * n3[2]
    diag = math.hypot(width, height)
    if abs(denom) > 1e-9:
        f2 = -(n2[0] * n3[0] + n2[1] * n3[1]) / denom
        if f2 > 0 and 0.3 * diag < math.sqrt(f2) < 6 * diag:
            r = math.sqrt((n2[0] ** 2 + n2[1] ** 2 + f2 * n2[2] ** 2) / (n3[0] ** 2 + n3[1] ** 2 + f2 * n3[2] ** 2))
            return r, f"perspective (focal length ~{math.sqrt(f2) / diag:.2f} x diagonal)"
    return affine, "affine (view nearly head-on)"


def geometry(corners, W, H, aspect="auto (recover from perspective)", margin=0.0):
    """Source quad (pixels), output size and aspect for normalized corners on a W x H image.

    js/corner_pin.js ports this line for line (outputGeometry) so its live preview has
    exactly this size; downstream crop coordinates depend on the two agreeing.
    """
    quad = [[x * W, y * H] for x, y in corners]
    if not is_convex(quad):
        raise ValueError("Perspective Correct: the four handles don't outline the print. Two are on top of each other, "
                         "three are in a line, or one is inside the others. Drag each handle onto a corner of the print.")
    tl, tr, br, bl = quad
    w_edges = (_dist(tl, tr) + _dist(bl, br)) / 2
    h_edges = (_dist(tl, bl) + _dist(tr, br)) / 2
    spec = ASPECTS[aspect]
    if spec is None:
        ratio, method = recover_aspect(quad, W, H)
        # prints come in standard sizes, so the ratio snaps to one when the estimate is within 2.5% of it
        long_short = max(ratio, 1 / ratio)
        label, std = min(((k, v) for k, v in ASPECTS.items() if isinstance(v, float)),
                         key=lambda kv: abs(math.log(long_short / kv[1])))
        if abs(long_short / std - 1) <= 0.025:
            method += f", snapped from {long_short:.3f} to {label}"
            ratio = std if ratio >= 1 else 1 / std
    elif spec == "edges":
        ratio, method = w_edges / h_edges, "average edge lengths"
    else:
        # Python and JS hypot can round equal edge lengths differently. Break ties in landscape.
        landscape = w_edges >= h_edges * (1 - 1e-12)
        ratio, method = (spec if landscape else 1 / spec), f"fixed {aspect}"

    # the output keeps the resolution, with as many pixels as the quad's longest edges span
    area = max(_dist(tl, tr), _dist(bl, br)) * max(_dist(tl, bl), _dist(tr, br))
    out_w = max(8, round(math.sqrt(area * ratio) * (1 + 2 * margin)))
    out_h = max(8, round(math.sqrt(area / ratio) * (1 + 2 * margin)))
    return quad, out_w, out_h, ratio, method


def fit_mask(mask, H, W):
    """A mask [h, w] at the image's size H x W: stretched to it when drawn at another size, clamped to 0..1."""
    mask = mask.to(torch.float32).clamp(0, 1)
    if tuple(mask.shape) != (H, W):
        mask = F.interpolate(mask[None, None], size=(H, W), mode="bilinear", align_corners=False,
                             antialias=True)[0, 0].clamp(0, 1)
    return mask


def warp(img, corners, aspect="auto (recover from perspective)", margin=0.0, masks=()):
    """img [H, W, C] float -> rectified [h, w, C] and info. Corners are normalized TL TR BR BL.

    masks ([h, w] each, stretched to the image's size first) go through the very same grid as info["masks"].
    """
    H, W, C = img.shape
    quad, out_w, out_h, ratio, method = geometry(corners, W, H, aspect, margin)

    Hm = homography([[0, 0], [1, 0], [1, 1], [0, 1]], quad).to(img.device)
    u = (torch.arange(out_w, device=img.device, dtype=torch.float64) + 0.5) / out_w * (1 + 2 * margin) - margin
    v = (torch.arange(out_h, device=img.device, dtype=torch.float64) + 0.5) / out_h * (1 + 2 * margin) - margin
    vv, uu = torch.meshgrid(v, u, indexing="ij")
    pts = torch.stack([uu, vv, torch.ones_like(uu)], -1) @ Hm.T
    xy = pts[..., :2] / pts[..., 2:3]
    grid = torch.stack([xy[..., 0] / W * 2 - 1, xy[..., 1] / H * 2 - 1], -1).to(img.dtype)
    out = F.grid_sample(img.permute(2, 0, 1)[None], grid[None], mode="bicubic", padding_mode="border",
                        align_corners=False)[0].permute(1, 2, 0).clamp(0, 1)
    info = {"size": (out_w, out_h), "ratio": ratio, "method": method}
    if masks:
        # bilinear: bicubic rings at a hard mask edge. Border padding, like the image: where the margin reaches past
        # the scan, the image repeats its edge pixels, so a mask drawn up to the edge covers that band too.
        m = torch.stack([fit_mask(k.to(img.device), H, W) for k in masks])[None]
        info["masks"] = list(F.grid_sample(m, grid[None].to(m.dtype), mode="bilinear", padding_mode="border",
                                           align_corners=False)[0].clamp(0, 1))
    return out, info


# Automatic corners are classical and deliberately cautious: anything they aren't sure of falls back to the saved corners.

CORNERS_MODES = ["manual", "auto: print", "auto: photo inside mount"]
ANALYSIS = 512      # long side the region is found at; _refine() then moves each side onto the full-res edge
MIN_FIT = 0.96      # least overlap (IoU) of the region and its quad: prints score 0.98+, blobs and clutter less
MIN_AREA = 0.05     # of the frame (or card); smaller regions are dust, text or a stain


def _dilate(m):
    # 3x3, separable on bool tensors: max_pool2d is far slower on the CPU, and _grow runs this hundreds of times
    m = m | F.pad(m[1:], (0, 0, 0, 1)) | F.pad(m[:-1], (0, 0, 1, 0))
    return m | F.pad(m[:, 1:], (0, 1)) | F.pad(m[:, :-1], (1, 0))


def _erode(m):
    return ~_dilate(~m)


def _grow(seed, allowed):
    while True:
        prev = seed
        for _ in range(16):
            seed = _dilate(seed) & allowed
        if torch.equal(prev, seed):
            return seed


def _segment(small, inset, mount):
    """(mask, bg, reason or None): the region of small [h, w, 3] unlike its border ring's color, holes filled.

    The ring starts `inset` (of the short side) in. A card mount ages unevenly and has gilt lines, so it may vary more.
    """
    h, w, _ = small.shape
    i0, d = round(inset * min(h, w)), max(2, round(0.02 * min(h, w)))
    box = torch.zeros(h, w, dtype=torch.bool)
    box[i0:h - i0, i0:w - i0] = True
    ring = box.clone()
    ring[i0 + d:h - i0 - d, i0 + d:w - i0 - d] = False
    bg = small[ring].median(0).values
    dist = (small - bg).norm(dim=-1)
    # the median ring pixel's distance is the background's own variation (grain, lid texture, uneven light)
    noise = float(dist[ring].median())
    thr = max(0.08, 4 * noise)
    if noise > (0.06 if mount else 0.04) or float((dist[ring] <= thr).float().mean()) < (0.6 if mount else 0.85):
        return None, bg, "no flat background around the edges"
    fg = (dist > thr) & box
    fg = _dilate(_erode(fg)) & fg  # opening: a 1 px gilt line or hair doesn't wall off the background
    # whatever background can't reach the ring is inside the print (a white sky on a white lid), so it counts too
    outside = _grow(ring & ~fg, box & ~fg)
    # keep one piece, the thickest: grow it from the pixel deepest inside (the last left by repeated erosion)
    core = region = box & ~outside
    while (inner := _erode(core)).any():
        core = inner
    start = torch.zeros(h * w, dtype=torch.bool)
    start[core.flatten().nonzero()[:1]] = True
    region = _grow(start.view(h, w), region)
    if float(region.float().mean()) < MIN_AREA * float(box.float().mean()):
        return None, bg, "no print edge found against the background"
    if region[i0].any() or region[h - i0 - 1].any() or region[:, i0].any() or region[:, w - i0 - 1].any():
        return None, bg, "the print runs off the edge of the frame"
    return region, bg, None


def _line(pts):
    """Total least squares line through pts [n, 2]: (centroid, unit direction)."""
    c = pts.mean(0)
    _, _, v = torch.linalg.svd(pts - c, full_matrices=False)
    return c, v[0]


def _corners(lines):
    """Where consecutive (point, direction) side lines meet: a convex quad, or None."""
    q = []
    for (c1, u1), (c2, u2) in zip(lines[-1:] + lines[:-1], lines):
        den = float(u1[0] * u2[1] - u1[1] * u2[0])
        if abs(den) < 1e-9:
            return None
        t = float((c2[0] - c1[0]) * u2[1] - (c2[1] - c1[1]) * u2[0]) / den
        q.append([float(c1[0] + t * u1[0]), float(c1[1] + t * u1[1])])
    return q if is_convex(q) else None


def _fit_quad(region):
    """A quad (pixels, TL TR BR BL) fitted to the region's outline, and its overlap (IoU) with the region."""
    ys, xs = (region & ~_erode(region)).nonzero(as_tuple=True)
    pts = torch.stack([xs, ys], 1).double() + 0.5
    # first guess: the outline's farthest pair (a diagonal) and the points farthest on each side of it
    few = pts[::max(1, len(pts) // 1500)]
    i, j = divmod(int(torch.cdist(few, few).argmax()), len(few))
    a, b = few[i], few[j]
    side = (b[0] - a[0]) * (few[:, 1] - a[1]) - (b[1] - a[1]) * (few[:, 0] - a[0])
    q = order_corners([a.tolist(), b.tolist(), few[side.argmax()].tolist(), few[side.argmin()].tolist()])
    if not is_convex(q):
        return None, 0.0
    # then a line through the outline along the middle of each side, refitted without outliers (a torn corner, a tab)
    for _ in range(3):
        lines = []
        for k in range(4):
            a, b = torch.tensor(q[k], dtype=torch.float64), torch.tensor(q[(k + 1) % 4], dtype=torch.float64)
            n = float((b - a).norm())
            u = (b - a) / n
            t = (pts - a) @ u / n
            off = (pts - a) @ torch.stack([u[1], -u[0]])
            near = pts[(t > 0.1) & (t < 0.9) & (off.abs() < max(2.0, 0.03 * n))]
            if len(near) < 8:
                return None, 0.0
            c, d = _line(near)
            r = ((near - c) @ torch.stack([d[1], -d[0]])).abs()
            lines.append(_line(near[r <= max(1.0, 2 * float(r.median()))]))
        q = _corners(lines)
        if q is None:
            return None, 0.0
    yy, xx = (torch.stack(torch.meshgrid(*[torch.arange(n) for n in region.shape], indexing="ij")).double() + 0.5)
    inside = torch.ones_like(region)
    for k in range(4):
        (ax, ay), (bx, by) = q[k], q[(k + 1) % 4]
        inside &= (bx - ax) * (yy - ay) - (by - ay) * (xx - ax) >= 0
    return q, float((inside & region).sum()) / max(1.0, float((inside | region).sum()))


def _refine(img, quad, backgrounds, reach):
    """Move each side of quad (pixels of img [H, W, 3]) onto the strongest step away from its background:
    found at ANALYSIS px, the sides are off by a pixel there, several at full size. Each side then moves in as far as
    the edge bends inward along 95% of it, so a wavy or bowed print leaves no sliver of background along the crop.
    """
    H, W, _ = img.shape
    s = torch.arange(reach, -reach - 1e-9, -0.25, dtype=torch.float64)        # outside to inside
    t = torch.linspace(0.03, 0.97, 96, dtype=torch.float64)
    lines = []
    for k, bg in enumerate(backgrounds):
        if bg is None:  # keep the frame edge or the line fitted to a faint margin
            lines.append(None)
            continue
        a, b = torch.tensor(quad[k], dtype=torch.float64), torch.tensor(quad[(k + 1) % 4], dtype=torch.float64)
        u = (b - a) / (b - a).norm()
        out = torch.stack([u[1], -u[0]])
        base = a + t[:, None] * (b - a)                                        # [T, 2]
        along = torch.tensor([-2.0, -1.0, 0.0, 1.0, 2.0], dtype=torch.float64)  # average a little along the side
        p = base[:, None, None] + s[None, :, None, None] * out + along[None, None, :, None] * u  # [T, S, 5, 2]
        grid = torch.stack([p[..., 0] / W * 2 - 1, p[..., 1] / H * 2 - 1], -1).reshape(1, len(t), -1, 2)
        rgb = F.grid_sample(img.permute(2, 0, 1)[None], grid.to(img), mode="bilinear", padding_mode="border",
                            align_corners=False)[0].permute(1, 2, 0).reshape(len(t), len(s), 5, -1).cpu()
        prof = (rgb - bg).norm(dim=-1).mean(-1).double()                       # [T, S], on the CPU like the rest
        step = prof[:, 4:] - prof[:, :-4]                                      # rise over one pixel, going inward
        best = step.argmax(1)
        ok = step.gather(1, best[:, None])[:, 0] > 0.04
        pos = (base + s[best + 2][:, None] * out)[ok]
        if len(pos) >= 12:   # refit without samples off the line (dust on the lid, a torn edge)
            c, d = _line(pos)
            r = ((pos - c) @ torch.stack([d[1], -d[0]])).abs()
            keep = pos[r <= max(0.75, 3 * float(r.median()))]
        if len(pos) < 12 or len(keep) < 12:
            lines.append(None)
            continue
        c, d = _line(keep)
        n = torch.stack([d[1], -d[0]]) if float(torch.stack([d[1], -d[0]]) @ out) > 0 else torch.stack([-d[1], d[0]])
        # A real bend spans neighboring samples. Suppress isolated texture peaks
        # without losing bends that the straight-line fit rejected as outliers.
        offsets = (pos - c) @ n
        smooth = offsets.unfold(0, 5, 1).median(dim=1).values
        inset = min(reach / 2, max(0.0, -float(smooth.quantile(0.05))))
        lines.append((c - inset * n, d))
    coarse = [_line(torch.tensor([quad[k], quad[(k + 1) % 4]], dtype=torch.float64)) for k in range(4)]
    return _corners([fine or rough for fine, rough in zip(lines, coarse)]) or quad


def _find(small, inset=0.0, mount=False):
    """(quad in pixels of small, fit, bg, reason): reason is None when the quad can be trusted."""
    region, bg, why = _segment(small, inset, mount)
    if why:
        return None, 0.0, bg, why
    q, fit = _fit_quad(region)
    if q is None or fit < MIN_FIT:
        return None, fit, bg, f"the outline isn't a clean four-sided shape (fit {fit:.2f})"
    return q, fit, bg, None


def _trim_side(gray, faint=False):
    """Look inward from the top of a tightly scanned print. Return edge samples, background and support."""
    h, w = gray.shape
    cut = round(0.16 * w)  # skip corners, where the other margins cross this one
    band = gray[:round(0.2 * h), cut:w - cut]
    border = float(band[:2].median())
    if 0.25 < border < 0.75 or (band[:2] - border).abs().median() > 0.04:
        return None
    if faint:
        # Pale sky can differ from the paper by just a few gray levels. Average along the
        # edge to suppress grain and require a continuous strip of light paper up to it.
        if border < 0.85:
            return None
        band = F.avg_pool1d(band[:, None], 11, stride=1, padding=5, count_include_pad=False)[:, 0]

    # First clear step out of the paper (or black rim), then its local peak. A scanner shadow
    # can precede the actual edge by several pixels. Searching deeper picks up detail in the photo.
    dark = border < 0.5
    step = band[2:] - band[:-2] if dark else band[:-2] - band[2:]
    diff = (band[:-2] - border).abs()
    if faint:
        ok, start = ((step > 0.012) & (diff.cummax(0).values < 0.04)).max(0)
    else:
        ok, start = ((step > 0.055) & (diff < 0.1)).max(0)
    depth = torch.arange(len(step))[:, None]
    peak = step.masked_fill((depth < start) | (depth > start + 6), -1).argmax(0)
    if not dark and not faint:
        # A thin black line between white paper and the picture has a second, opposite edge.
        rim = (depth > peak) & (depth <= peak + 0.025 * min(h, w)) & (band[:-2] < 0.32) & (step < -0.12)
        returns, inner = rim.max(0)
        if (ok & returns).float().mean() >= 0.75:
            ok, peak, dark = ok & returns, inner, True

    x = torch.arange(len(peak)).double() + cut + 0.5
    y = peak.double() + 1.5
    # Estimate the tilt from the median depth in each half, ignoring scratches and stains.
    left, right = ok & (x < w / 2), ok & (x >= w / 2)
    if not left.any() or not right.any():
        return None
    slope = (y[right].median() - y[left].median()) / (x[right].median() - x[left].median())
    offset = y - x * slope
    good = ok & ((offset - offset[ok].median()).abs() <= 2)
    support = float(good.float().mean())
    if abs(slope) > 0.06 or support < (0.80 if faint else 0.70):
        return None
    pts = torch.stack([x[good], y[good]], 1)
    if faint:
        # Single-pixel gradients at full resolution are mostly grain here. Keep the averaged
        # line and move half an analysis pixel inside it to allow for rounding.
        pts[:, 1] += 0.5
        return pts, None, support
    return pts, torch.full((3,), 0.0 if dark else 1.0), support


def _scan_trim(small):
    """Fallback for near-full-frame scans where there is no single background ring."""
    h, w, _ = small.shape
    if min(w, h) < 32:
        return None
    gray = small.mean(-1)
    frame = torch.tensor(FULL, dtype=torch.float64) * torch.tensor([w, h])
    sides = [_trim_side(torch.rot90(gray, k)) for k in range(4)]
    lines, backgrounds, scores = [], [], []
    for k, side in enumerate(sides):
        a, b = frame[k], frame[(k + 1) % 4]
        # Only a clear edge on an adjacent side can corroborate a faint one.
        if side is None and (sides[k - 1] or sides[(k + 1) % 4]):
            side = _trim_side(torch.rot90(gray, k), faint=True)
        if side is None:
            lines.append((a, b - a))
            backgrounds.append(None)
            continue
        pts, bg, score = side
        along = (b - a) / (b - a).norm()
        inward = torch.stack([-along[1], along[0]])
        lines.append(_line(a + pts[:, :1] * along + pts[:, 1:] * inward))
        backgrounds.append(bg)
        scores.append(score)
    if len(scores) < 2:
        return None
    q = _corners(lines)
    # A line meeting the frame at zero can intersect a few ulps outside it.
    if q is None or any(not (-1e-6 <= x <= w + 1e-6 and -1e-6 <= y <= h + 1e-6) for x, y in q):
        return None
    return q, sum(scores) / len(scores), backgrounds


def find_print(img, inside_mount=False):
    """Corners of the print in img [H, W, 3]: {"corners": normalized TL TR BR BL or None, "confidence", "reason"}.

    With inside_mount, the same search runs again inside the card (the whole frame if no card
    stands out) with the mount as the background. corners is None when nothing could be trusted.
    """
    img = img[..., :3].float()
    H, W, _ = img.shape
    s = min(1.0, ANALYSIS / max(H, W))
    small = F.interpolate(img.permute(2, 0, 1)[None], size=(max(8, round(H * s)), max(8, round(W * s))),
                          mode="area")[0].permute(1, 2, 0).cpu()
    h, w, _ = small.shape
    reach = 1.5 * max(H / h, W / w) + 2
    q, fit, bg, why = _find(small)
    search_card = inside_mount and q is not None
    reason = "print found"
    if inside_mount and q is None:  # no separate card, try the frame itself as the mount
        q, fit, bg, why = _find(small, 0.02, mount=True)
        reason = "photo found inside the mount (the frame is the card)"
        why = f"no card or photo found: {why}"
    backgrounds = [bg] * 4
    if q is None:
        trim = _scan_trim(small)
        if trim is None:
            return {"corners": None, "confidence": fit, "reason": why}
        q, fit, backgrounds = trim
        reason = "print found along the scan margins"
    card = _refine(img, [[x * W / w, y * H / h] for x, y in q], backgrounds, reach)
    card = [[x / W, y / H] for x, y in card]
    if not search_card:
        return {"corners": _rounded(card), "confidence": fit, "reason": reason}

    rect, _ = warp(small, card, "auto (average edge lengths)")
    q, inner_fit, bg, inner_why = _find(rect, 0.02, mount=True)
    if q is None:
        return {"corners": _rounded(card), "confidence": fit,
                "reason": f"card found, but no photo inside it ({inner_why}), used the card's corners"}
    rh, rw, _ = rect.shape
    Hm = homography(FULL, card)
    q = [Hm @ torch.tensor([x / rw, y / rh, 1.0], dtype=torch.float64) for x, y in q]
    q = [[float(p[0] / p[2]) * W, float(p[1] / p[2]) * H] for p in q]
    if not is_convex(q):
        return {"corners": None, "confidence": 0.0, "reason": "no card or photo found: the outline folds over"}
    photo = _refine(img, q, [bg] * 4, reach)
    return {"corners": _rounded([[x / W, y / H] for x, y in photo]), "confidence": inner_fit,
            "reason": "photo found inside the mount"}


def source_file(prompt, node_id):
    """The file name a node's image comes straight from, as Load Image's image input names it, or None. The corner
    editor compares it with the file loaded now, so it draws a run's found corners only over the photo they're on."""
    inputs = lambda nid: ((prompt or {}).get(str(nid)) or {}).get("inputs") or {}
    link = inputs(node_id).get("image")
    if not (isinstance(link, list) and link):
        return None
    name = inputs(link[0]).get("image")
    return name if isinstance(name, str) and name else None


def _rounded(corners):
    # as the editor stores corners, so its preview of the detected quad has exactly the server's size
    return [[round(x, 5), round(y, 5)] for x, y in order_corners(corners)]
