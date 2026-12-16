"""Color-only restoration: the original's fine detail at full resolution, the colorized result's color.

Fibo's output lines up with its input, which is the original crop scaled (stretched, or scaled
and center-cropped). This finds that frame in the original, refines the alignment by phase
correlation, and builds the image in OKLab from these parts.
- fine lightness detail of the original (facial features, hair, grain: where identity lives),
- broad lightness of the colorized result (exposure, the sky's tone, large stains),
- the colorized result's a/b color, upsampled with a guided filter steered by the original's
  lightness so color edges follow the original's edges instead of bleeding across them.

With remove_damage, fine detail that the original has and the colorized result doesn't (dust, scratches,
cracks, creases, flaking: damage an edit model repaired) is taken from the colorized result instead.
"""
import math

import torch
import torch.nn.functional as F

from .color import oklab_to_srgb, srgb_to_oklab
from .effects import wide_blur
from .scene import detect_padding


def _resize(x, h, w, mode="area"):
    kw = {} if mode == "area" else {"align_corners": False}
    return F.interpolate(x.permute(2, 0, 1)[None], size=(h, w), mode=mode, **kw)[0].permute(1, 2, 0)


def _box(x, r):
    """Mean over a (2r+1)^2 window of [C, H, W], edge-normalized, via cumulative sums."""
    def along(t, dim):
        n = t.shape[dim]
        c = torch.cumsum(t, dim)
        idx = torch.arange(n, device=t.device)
        hi = (idx + r).clamp(max=n - 1)
        lo = idx - r - 1
        s = c.index_select(dim, hi) - torch.where(
            (lo >= 0).view([-1 if d == dim else 1 for d in range(t.dim())]),
            c.index_select(dim, lo.clamp(min=0)), torch.zeros((), device=t.device, dtype=t.dtype))
        cnt = (hi - lo.clamp(min=-1)).to(t.dtype)
        return s / cnt.view([-1 if d == dim else 1 for d in range(t.dim())])
    return along(along(x, 1), 2)


def guided_upsample(guide_full, guide_low, src_low, r=2, eps=2e-4):
    """Fast guided filter, which fits src ~ a*guide + b locally at low res and applies it at full res.

    guide_full [H, W], guide_low [h, w], src_low [h, w, C] -> [H, W, C].
    """
    I = guide_low[None]
    p = src_low.permute(2, 0, 1)
    mI, mp = _box(I, r), _box(p, r)
    var = _box(I * I, r) - mI * mI
    cov = _box(I * p, r) - mI * mp
    a = cov / (var + eps)
    b = mp - a * mI
    a, b = _box(a, r), _box(b, r)
    H, W = guide_full.shape
    up = lambda t: F.interpolate(t[None], size=(H, W), mode="bilinear", align_corners=False)[0]
    return (up(a) * guide_full[None] + up(b)).permute(1, 2, 0)


EDGE_EPS = 0.02  # guided-filter eps on OKLab L: edges with local variance well above this stay in the base


def _self_guided(I, r, eps):
    """Edge-preserving smoothing of I [H, W] (guided filter with I as its own guide)."""
    x = I[None]
    m = _box(x, r)
    var = _box(x * x, r) - m * m
    a = var / (var + eps)
    b = m - a * m
    return (_box(a, r) * x + _box(b, r))[0]


def _phase_shift(ref, mov, max_frac=0.03):
    """Integer (dy, dx) to move `mov` onto `ref` (both [h, w]), from gradient phase correlation."""
    def grad(t):
        gy = F.pad(t[1:] - t[:-1], (0, 0, 0, 1))
        gx = F.pad(t[:, 1:] - t[:, :-1], (0, 1, 0, 0))
        g = torch.hypot(gx, gy)
        return g - g.mean()
    h, w = ref.shape
    win = torch.outer(torch.hann_window(h, device=ref.device), torch.hann_window(w, device=ref.device))
    A, B = torch.fft.rfft2(grad(ref) * win), torch.fft.rfft2(grad(mov) * win)
    R = A * B.conj()
    corr = torch.fft.irfft2(R / (R.abs() + 1e-9), s=(h, w))
    lim_y, lim_x = max(1, int(h * max_frac)), max(1, int(w * max_frac))
    corr = torch.roll(corr, (lim_y, lim_x), (0, 1))[:2 * lim_y + 1, :2 * lim_x + 1]
    k = int(torch.argmax(corr))
    return k // corr.shape[1] - lim_y, k % corr.shape[1] - lim_x


def _local_range(t, k):
    """Per-pixel min and max of t [h, w] over a k x k window."""
    x = t[None, None]
    return -F.max_pool2d(-x, k, 1, k // 2)[0, 0], F.max_pool2d(x, k, 1, k // 2)[0, 0]


def _excess_detail(L_o, L_c, r, tol):
    """How far the original's fine detail falls outside what the repaired image has within `tol` pixels.

    L_o, L_c [h, w] are aligned at the same size. Features both images share (eyes, hair, folds) stay near 0
    even when they're a pixel or two apart; damage the repair removed (a speck, a crack) stands out.
    """
    d_o = L_o - _self_guided(L_o, r, EDGE_EPS)
    d_c = L_c - _self_guided(L_c, r, EDGE_EPS)
    lo, hi = _local_range(d_c, tol)
    return torch.maximum(lo - d_o, d_o - hi).clamp(min=0)


def _soft_ellipse(out, cx, cy, rx, ry, feather=0.3):
    """Raise out [H, W] to an ellipse at (cx, cy) with radii (rx, ry): 1 inside, falling to 0 over `feather` of the radius."""
    H, W = out.shape
    x0, x1 = max(0, int(cx - rx * (1 + feather))), min(W, int(cx + rx * (1 + feather)) + 1)
    y0, y1 = max(0, int(cy - ry * (1 + feather))), min(H, int(cy + ry * (1 + feather)) + 1)
    if x0 >= x1 or y0 >= y1:
        return
    yy, xx = torch.meshgrid(torch.arange(y0, y1, device=out.device, dtype=torch.float32),
                            torch.arange(x0, x1, device=out.device, dtype=torch.float32), indexing="ij")
    t = torch.hypot((xx - cx) / rx, (yy - cy) / ry) - 1
    out[y0:y1, x0:x1] = torch.maximum(out[y0:y1, x0:x1], 1 - (t / feather).clamp(0, 1))


DAMAGE_LOW = 0.05   # OKLab L excess at the colorized result's size: cracks, creases, larger specks
DAMAGE_FULL = 0.06  # at full size: dust and specks too small to survive the downscale
LOST_FACE = 0.5     # a face with more of its box damaged than this is taken whole from the colorized image


def damage_mask(orig, L_full, L_low, L_c, sensitivity=1.0, repair=None, protect=None, faces=None):
    """([H, W] in 0..1, the faces taken whole): where the original's fine detail is damage that the colorized/repaired
    image removed.

    Eyes need twice the evidence: a catchlight or a lash looks like a speck, and eyes carry identity. A face that is
    mostly damage is taken whole instead, since a patchwork of the scan's few intact pieces and the repair looks worse
    than either. `repair` and `protect` ([H, W], drawn by the user) add to the detected damage and remove from it;
    protected pixels count as intact when deciding whether a face is lost, and the face stays out of them.
    """
    from . import faceid
    Hh, Ww = L_full.shape
    h, w = L_c.shape
    s = Hh / h
    faces = faceid.detect(orig) if faces is None else faces
    eyes = torch.zeros(Hh, Ww, device=L_full.device)
    for f in faces:
        (lx, ly), (rx, ry) = f["eyes"]
        d = math.hypot(rx - lx, ry - ly)
        for ex, ey in ((lx, ly), (rx, ry)):
            _soft_ellipse(eyes, ex, ey, 0.42 * d, 0.42 * d / 1.6)
    ex_low = _excess_detail(L_low, L_c, max(2, round(0.01 * min(h, w))), 3)
    m_low = (ex_low > DAMAGE_LOW / sensitivity * (1 + F.interpolate(eyes[None, None], size=(h, w), mode="area")[0, 0])).float()
    m_low = F.max_pool2d(m_low[None, None], 5, 1, 2)                       # cover the damage's soft edges
    m_low = F.interpolate(m_low, size=(Hh, Ww), mode="bilinear", align_corners=False)[0, 0]
    # the upscaled colorized frame has no detail finer than its own pixels, so the full-size pass allows more offset
    L_up = F.interpolate(L_c[None, None], size=(Hh, Ww), mode="bicubic", align_corners=False)[0, 0]
    ex_full = _excess_detail(L_full, L_up, max(2, round(0.004 * min(Hh, Ww))), 2 * math.ceil(s) + 1)
    m_full = F.max_pool2d((ex_full > DAMAGE_FULL / sensitivity * (1 + eyes)).float()[None, None], 3, 1, 1)[0, 0]
    mask = _box(torch.maximum(m_low, m_full)[None], max(1, round(s)))[0].clamp(0, 1)
    if repair is not None:
        mask = torch.maximum(mask, repair)
    # Faces are judged in order, each on the mask with the earlier lost faces' ellipses in it, so a face taken whole
    # can tip a damaged neighbor over too (as in 0.3.1). Protected pixels count as intact when judging; protection
    # itself is applied once, at the end.
    lost = []
    for f in faces:
        x0, y0, x1, y1 = (int(v) for v in f["box"])
        box = mask[max(0, y0):y1, max(0, x0):x1]
        if protect is not None:
            box = box * (1 - protect[max(0, y0):y1, max(0, x0):x1])
        if (box > 0.5).float().mean() > LOST_FACE:
            _soft_ellipse(mask, (x0 + x1) / 2, (y0 + y1) / 2, 0.62 * (x1 - x0), 0.62 * (y1 - y0))
            lost.append(f)
    if protect is not None:
        mask = mask * (1 - protect)
    return mask, lost


def _user_masks(masks, H, W, crop, r):
    """Masks drawn on the original ([H, W] or another size, then stretched to it) -> their matched crop, feathered
    outward by about 2r, so all of what was drawn takes full effect.

    Returns ({name: mask}, {name: "empty" or the size it was drawn at}). An empty mask (Load Image's placeholder
    for a photo without one) counts as not connected.
    """
    Y0, Y1, X0, X1 = crop
    out, notes = {}, {}
    for name, m in masks.items():
        if m is None:
            continue
        m = m.to(torch.float32).clamp(0, 1)
        if not float(m.max()) > 0:
            notes[name] = "empty"
            continue
        if tuple(m.shape) != (H, W):
            notes[name] = f"{m.shape[1]}x{m.shape[0]}"
            m = F.interpolate(m[None, None], size=(H, W), mode="bilinear", align_corners=False, antialias=True)[0, 0]
        m = m[Y0:Y1, X0:X1][None, None]
        m = F.max_pool2d(F.max_pool2d(m, (1, 2 * r + 1), 1, (0, r)), (2 * r + 1, 1), 1, (r, 0))
        out[name] = _box(m[0], r)[0].clamp(0, 1)
    return out, notes


TONE_BINS = 20  # lightness bins for the print tone; sepia shifts warmer in the midtones than in the highlights


def fit_print_tone(L, ab, keep):
    """The print's own tint as a function of lightness: median a/b per lightness bin of the pixels in `keep`,
    smoothed, [TONE_BINS, 2], and how many pixels each bin had.

    A median ignores JPEG chroma noise (a gray scan comes back gray) and stains covering less than half of a bin.
    Bins with few pixels (deep shadows, clipped whites) lean on the median of the whole print instead of guessing.
    """
    L, ab = L[keep], ab[keep]
    if not L.numel():
        return torch.zeros(TONE_BINS, 2, device=ab.device), [0] * TONE_BINS
    overall = ab.median(0).values
    k = max(50.0, 0.002 * L.numel())   # a bin with this many pixels is weighted half its own, half the overall
    idx = (L * TONE_BINS).long().clamp(0, TONE_BINS - 1)
    rows, counts = [], []
    for i in range(TONE_BINS):
        sel = ab[idx == i]
        n = sel.shape[0]
        rows.append((n * sel.median(0).values + k * overall) / (n + k) if n else overall)
        counts.append(n)
    c = torch.stack(rows)
    c = torch.cat([c[:1], c, c[-1:]])
    return (c[:-2] + 2 * c[1:-1] + c[2:]) / 4, counts


def apply_print_tone(curve, L):
    """a/b [H, W, 2] for lightness L [H, W] from a fit_print_tone curve, interpolated between bin centers."""
    x = (L * TONE_BINS - 0.5).clamp(0, TONE_BINS - 1)
    i0 = x.floor().long().clamp(max=TONE_BINS - 2)
    t = (x - i0)[..., None]
    return curve[i0] * (1 - t) + curve[i0 + 1] * t


def describe_print_tone(curve, counts):
    """For the report: {"kind": warm, cool, split, neutral or unmeasured, "parts": [(range, a, b), ...]}, the tint
    where it's strongest, plus any other range tinted clearly differently (brown shadows under greenish whites).
    Only lightness bins the print really has count."""
    total = sum(counts)
    if not total:
        return {"kind": "unmeasured", "parts": []}
    best = {}
    for i, n in enumerate(counts):
        Lc = (i + 0.5) / TONE_BINS
        r = "shadows" if Lc < 0.45 else "midtones" if Lc < 0.8 else "highlights"
        a, b = float(curve[i, 0]), float(curve[i, 1])
        if n >= 0.02 * total and (r not in best or math.hypot(a, b) > math.hypot(*best[r])):
            best[r] = (a, b)
    main = max(best, key=lambda r: math.hypot(*best[r]))
    if math.hypot(*best[main]) < 0.004:
        return {"kind": "neutral", "parts": []}
    hue = lambda r: math.degrees(math.atan2(best[r][1], best[r][0]))
    others = [r for r in ("shadows", "midtones", "highlights") if r != main and r in best
              and math.hypot(*best[r]) >= 0.008 and abs((hue(r) - hue(main) + 180) % 360 - 180) > 60]
    kind = "split" if others else "warm" if -45 <= hue(main) <= 120 else "cool"
    return {"kind": kind, "parts": [(r, *best[r]) for r in [main] + others]}


def edge_ramp(shape, sides, width, faces=(), device=None):
    """How much to fade the original's detail near padded sides: [H, W], 1 at the padding's edge easing to 0 at
    `width` px inside, 0 beyond and along unpadded sides; and how many faces near those sides were left out.

    A generated margin is clean while the scan has grain and paper texture right up to its edge, and that change
    of texture is the seam. A face inside the fade keeps the scan's detail: identity lives there, and a seam across
    a face cut by the edge is the lesser harm.
    """
    H, W = shape
    y = torch.arange(H, device=device, dtype=torch.float32)[:, None].expand(H, W)
    x = torch.arange(W, device=device, dtype=torch.float32)[None, :].expand(H, W)
    dist = torch.full((H, W), float("inf"), device=device)
    for side, d in sides.items():   # distance inside the original, from where the padding ends
        dist = torch.minimum(dist, {"top": y - d, "bottom": H - 1 - d - y, "left": x - d, "right": W - 1 - d - x}[side])
    t = (dist / width).clamp(0, 1)
    ramp = 1 - t * t * (3 - 2 * t)
    kept = 0
    for f in faces:
        x0, y0, x1, y1 = f["box"]
        near = ramp[max(0, int(y0)):int(y1) + 1, max(0, int(x0)):int(x1) + 1]
        if near.numel() and float(near.max()) > 0:
            face = torch.zeros(H, W, device=device)
            _soft_ellipse(face, (x0 + x1) / 2, (y0 + y1) / 2, 0.62 * (x1 - x0), 0.62 * (y1 - y0))
            ramp = ramp * (1 - face)
            kept += 1
    return ramp, kept


def color_only(original, colorized, detail_size=0.5, original_detail=1.0, remove_damage=0.0, color="colorized",
               repair_mask=None, protect_mask=None, keep_color=None, edge_transition=0.0):
    """original [H, W, 3] full res, colorized [h, w, 3] aligned with it up to scale + center crop.

    Lightness is split by scale. Broad light and shade (exposure, the sky's tone, stains) come
    from the colorized result, and the original gives the fine detail below `detail_size` percent
    of the short side (facial features, hair, grain). remove_damage > 0 (sensitivity, 1 = default)
    also drops the original's detail where it's damage the colorized result doesn't have. repair_mask and protect_mask
    ([H, W] drawn on the original) take the colorized detail there, or keep the original's, whatever remove_damage
    found; repair_mask works with remove_damage off too. color="none" (or the older keep_color=False) gives a neutral
    black-and-white result with the same lightness, and color="print tone" tints it like the original print: the
    original's a/b by lightness, fitted where its detail was kept, applied by the result's lightness. Near padded
    sides the original's detail fades out over edge_transition percent of the short side, so an outpainted margin
    meets the scan without a seam in its texture. Returns
    (image at the matched region of `original`, damage mask or None, info).
    """
    if keep_color is not None:
        color = keep_color
    if isinstance(color, bool):   # keep_color's old place and meaning
        color = "colorized" if color else "none"
    if color not in ("colorized", "none", "print tone"):
        raise ValueError(f"unknown color mode {color!r}")
    H, W = original.shape[:2]
    h, w = colorized.shape[:2]
    lab_c = srgb_to_oklab(colorized)

    def sample(bx, by, bw, bh):
        return srgb_to_oklab(_resize(original[round(by):round(by + bh), round(bx):round(bx + bw)], h, w))[..., 0]

    def score(a, b):  # normalized correlation of gradient magnitudes
        g = lambda t: torch.hypot(F.pad(t[:, 1:] - t[:, :-1], (0, 1)), F.pad(t[1:] - t[:-1], (0, 0, 0, 1)))
        ga, gb = g(a), g(b)
        ga, gb = ga - ga.mean(), gb - gb.mean()
        return float((ga * gb).sum() / (ga.norm() * gb.norm() + 1e-9))

    # Where the colorizer's frame sits in the original, by how the image was sized for it:
    # stretched to the new size, scaled to cover it and center-cropped, or center-cropped to
    # whole multiples of 16 at the same scale. Keep the best match.
    cover = (H * w / h, H) if W / H > w / h else (W, W * h / w)
    candidates = {"stretch": (0.0, 0.0, W, H), "cover crop": ((W - cover[0]) / 2, (H - cover[1]) / 2, *cover)}
    if 0 <= W - w < 64 and 0 <= H - h < 64:
        candidates["center crop"] = ((W - w) / 2, (H - h) / 2, w, h)
    scored = {k: score(lab_c[..., 0], sample(*v)) for k, v in candidates.items()}
    fit = max(scored, key=scored.get)
    x0, y0, bw, bh = candidates[fit]
    dy, dx = _phase_shift(lab_c[..., 0], sample(x0, y0, bw, bh))
    sx, sy = bw / w, bh / h
    x0 = min(max(0.0, x0 - dx * sx), W - bw)
    y0 = min(max(0.0, y0 - dy * sy), H - bh)
    X0, Y0, X1, Y1 = round(x0), round(y0), round(x0 + bw), round(y0 + bh)
    orig = original[Y0:Y1, X0:X1]
    lab_o = srgb_to_oklab(orig)
    L_full = lab_o[..., 0]
    L_low = srgb_to_oklab(_resize(orig, h, w))[..., 0]

    # color: guided upsampling of a/b steered by the original's lightness
    r = max(1, round(min(h, w) / 400))
    ab = guided_upsample(L_full, L_low, lab_c[..., 1:], r=r)

    # lightness: broad light and shade from the colorized result, fine detail from the original.
    # The split is edge-aware (guided filter): strong edges such as a head against the sky stay
    # with each image's own base, so the original's white-sky edge can't overshoot onto Fibo's
    # blue sky as a halo. Facial features are weaker than that and land in the detail.
    Hh, Ww = L_full.shape
    L_col = F.interpolate(lab_c[..., 0][None, None], size=(Hh, Ww), mode="bicubic", align_corners=False)[0, 0]
    r_px = max(1, round(detail_size / 100 * min(Hh, Ww)))
    base_o, base_c = _self_guided(L_full, r_px, EDGE_EPS), _self_guided(L_col, r_px, EDGE_EPS)
    detail = original_detail * (L_full - base_o) + (1 - original_detail) * (L_col - base_c)
    # where the colorizer changed the broad lightness a lot (a white sky made blue), the original's
    # texture there is paper and stains, so it fades out
    blur = lambda t: wide_blur(t[None], 2 * r_px)[0]
    agree = 1 - ((blur(L_full) - blur(L_col)).abs() - 0.12).clamp(0, 0.2) / 0.2
    L = base_c + agree * detail

    # Hand-drawn masks fade out over about the detail band's radius: a sharper edge would cut its texture in
    # half and leave a seam in the grain.
    user, notes = _user_masks({"repair_mask": repair_mask, "protect_mask": protect_mask}, H, W, (Y0, Y1, X0, X1),
                              max(1, r_px // 2))
    repair, protect = user.get("repair_mask"), user.get("protect_mask")
    mask, lost, faces = None, [], ()
    if remove_damage > 0:
        from . import faceid
        faces = faceid.detect(orig)
        mask, lost = damage_mask(orig, L_full, L_low, lab_c[..., 0], remove_damage, repair, protect, faces)
    elif repair is not None:  # manual repair only: exactly what was drawn, no face detection
        mask = repair if protect is None else repair * (1 - protect)
    # Near padded sides the colorized detail takes over too. The fade is separate from the damage mask (and
    # from the damage output); where both apply, the stronger one wins.
    pad = detect_padding(orig)
    pull, edge = mask, None
    if pad and edge_transition > 0:
        width = max(1, round(edge_transition / 100 * min(Hh, Ww)))
        # a face already taken whole from the colorized image has no scan detail left to keep at the edge
        ramp, kept = edge_ramp((Hh, Ww), pad["sides"], width, [f for f in faces if not any(f is g for g in lost)], L.device)
        if protect is not None:
            ramp = ramp * (1 - protect)
        pull = ramp if pull is None else torch.maximum(pull, ramp)
        # active: whether any fade is left once protect_mask has had its say (a mask over every padded side cancels it)
        edge = {"px": width, "sides": list(pad["sides"]), "faces_kept": kept, "active": float(ramp.max()) > 1e-3}
    if pull is not None:
        L = L + pull * (L_col - L)

    # padded bands have no original content, so the colorized result fills them
    m = None
    if pad:
        Hh, Ww = L.shape
        m = torch.zeros(Hh, Ww, device=L.device)
        s = pad["sides"]
        m[:s.get("top", 0)] = 1
        m[Hh - s.get("bottom", 0):] = 1
        m[:, :s.get("left", 0)] = 1
        m[:, Ww - s.get("right", 0):] = 1
        m = _box(m[None], max(2, round(min(Hh, Ww) * 0.004)))[0]
        full_c = _resize(lab_c, Hh, Ww, "bilinear")
        L = L + m * (full_c[..., 0] - L)
        ab = ab + m[..., None] * (full_c[..., 1:] - ab)

    tone = None
    if color == "none":
        ab = torch.zeros_like(ab)
    elif color == "print tone":
        # fitted on the print where its own detail was kept (not damage, repairs or padding), at about 1 MP
        keep = torch.ones_like(L, dtype=torch.bool)
        for out_of in (mask, m):
            if out_of is not None:
                keep &= out_of < 0.5
        st = max(1, round(math.sqrt(L.numel() / 1e6)))
        curve, counts = fit_print_tone(L_full[::st, ::st], lab_o[::st, ::st, 1:], keep[::st, ::st])
        ab = apply_print_tone(curve, L)
        tone = describe_print_tone(curve, counts)
    out = oklab_to_srgb(torch.cat([L[..., None], ab], -1))
    share = lambda m: None if m is None else float((m > 0.5).float().mean())
    return out, mask, {"damaged": share(mask), "faces_taken_whole": len(lost), "region": (X0, Y0, X1 - X0, Y1 - Y0), "shift_px": (dx, dy), "scale": (sx + sy) / 2,
                 "fit": fit, "match": scored[fit], "padding": bool(pad),
                 "repair": share(repair), "protected": share(protect), "mask_notes": notes, "print_tone": tone,
                 "edge": edge}


# the keys details() writes; Web Export keeps only these from its color_only input
DETAIL_KEYS = ("color", "damaged", "faces_taken_whole", "repair", "protected", "padding", "fit", "match")


def details(info, color, remove_damage):
    """What the result took from where, as JSON-ready data for Color Only's details output and Web Export's manifest.

    info is color_only's, color its color mode and remove_damage the sensitivity it ran with (0 = off). Shares of the
    photo and the alignment score are rounded to 3 decimals. faces_taken_whole is None when remove_damage was off: no
    face was judged, which a published 0 would hide. Nothing path-like or pixel-sized, so it's safe to publish.
    """
    r = lambda v: None if v is None else round(float(v), 3)
    return {"color": color, "damaged": r(info["damaged"]),
            "faces_taken_whole": int(info["faces_taken_whole"]) if remove_damage > 0 else None,
            "repair": r(info["repair"]), "protected": r(info["protected"]), "padding": bool(info["padding"]),
            "fit": info["fit"], "match": r(info["match"])}
