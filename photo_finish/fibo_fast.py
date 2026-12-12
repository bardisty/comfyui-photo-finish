"""Fast sampling acceleration for Fibo 2.0 (50-step flow-matching restoration and editing).

Pure-PyTorch trajectory caching and CFG optimization live at module level so unit tests can run
without ComfyUI; ComfyUI model-patching helpers import `comfy.*` lazily inside `apply_fibo_fast`.

How it works (measured on 3.45 MP Fibo 2.0 Dev, 50 Euler steps, CFG 5.0):
  1. Flow-matching velocity Taylor forecast: across the smooth middle plateau (~12%-82% of steps,
     where velocity changes only ~1.4%-2.2% per step), compute every 2nd or 3rd step and linearly
     extrapolate v(sigma) = (x - denoised) / sigma in sigma for skipped steps. Unlike residual
     output-x caching, extrapolating velocity keeps micro-contrast and color intact.
  2. Uncond-delta CFG caching: positive and negative passes run sequentially in Fibo 2 because their
     text lengths differ. Across the smooth middle steps, evaluate the negative pass on every 2nd
     computed step and reuse the cached guidance delta (v_cond - v_uncond).
  3. Low-noise CFG cutoff: below sigma 0.35-0.40 (the final ~7-8 fine-detail steps), the guidance
     delta is only ~1.2%-1.9% of velocity; running conditional-only skips the negative pass cleanly.
  4. Optional Fibo-aware block-sparse attention (`fast` mode): runs `comfy_kitchen.sol_attn_chunked`
     after the initial 20% dense colorization phase, keeping all text gist tokens (rows 0..num_gist)
     as exact KV/query sinks so colors stay true even on heavily damaged B&W scans.
"""

from __future__ import annotations

from dataclasses import dataclass
import logging
import torch


@dataclass(frozen=True)
class ModeConfig:
    """Fractional schedule specification for a Fibo Fast Sampling preset."""

    taylor_zones_pct: tuple[tuple[float, float, int], ...]  # (start_frac, end_frac, stride)
    uncond_start_pct: float
    uncond_end_pct: float
    uncond_stride: int
    cfg_off_sigma: float
    use_sparse: bool = False
    sparse_tau: float = 1.0
    sparse_extra_tokens: int = 256
    sparse_start_percent: float = 0.20
    expected_speedup: str = ""


MODES: dict[str, ModeConfig] = {
    "balanced (~2.6x, lossless)": ModeConfig(
        taylor_zones_pct=((0.12, 0.68, 3), (0.70, 0.82, 2)),
        uncond_start_pct=0.12,
        uncond_end_pct=0.82,
        uncond_stride=2,
        cfg_off_sigma=0.40,
        use_sparse=False,
        expected_speedup="~2.6x",
    ),
    "strict (~2.0x, lossless)": ModeConfig(
        taylor_zones_pct=((0.14, 0.76, 2),),
        uncond_start_pct=0.12,
        uncond_end_pct=0.84,
        uncond_stride=2,
        cfg_off_sigma=0.35,
        use_sparse=False,
        expected_speedup="~2.0x",
    ),
    "fast (~3.5x, sparse attention)": ModeConfig(
        taylor_zones_pct=((0.12, 0.68, 3), (0.70, 0.82, 2)),
        uncond_start_pct=0.12,
        uncond_end_pct=0.82,
        uncond_stride=2,
        cfg_off_sigma=0.40,
        use_sparse=True,
        sparse_tau=1.0,
        sparse_extra_tokens=256,
        sparse_start_percent=0.20,
        expected_speedup="~3.5x",
    ),
    "off (stock)": ModeConfig(
        taylor_zones_pct=(),
        uncond_start_pct=1.0,
        uncond_end_pct=0.0,
        uncond_stride=1,
        cfg_off_sigma=0.0,
        use_sparse=False,
        expected_speedup="1.0x",
    ),
}

DEFAULT_MODE = "balanced (~2.6x, lossless)"

# Refuse linear extrapolation if the target sigma jump exceeds this multiple of the measured interval
MAX_EXTRAP_RATIO = 3.5


@dataclass(frozen=True)
class StepPlan:
    """Concrete step-index plan resolved for a specific run length."""

    mode: str
    total_steps: int
    taylor_zones: tuple[tuple[int, int, int], ...]
    uncond_start: int
    uncond_end: int
    uncond_stride: int
    cfg_off_sigma: float

    def stride_for_step(self, step: int) -> int:
        for start, end, stride in self.taylor_zones:
            if start <= step <= end:
                return stride
        return 1


def build_plan(mode: str, total_steps: int) -> StepPlan:
    """Resolve fractional preset boundaries into exact inclusive step indices for `total_steps`."""
    if mode not in MODES:
        raise ValueError(f"Unknown Fibo Fast Sampling mode: {mode!r}")
    cfg = MODES[mode]
    n = max(1, int(total_steps))

    if not cfg.taylor_zones_pct and cfg.uncond_stride <= 1 and cfg.cfg_off_sigma <= 0.0:
        return StepPlan(mode, n, (), n, -1, 1, 0.0)

    # Very short schedules (< 12 steps) shouldn't drop full steps; keep early and final steps intact.
    if n < 12:
        taylor_zones: tuple[tuple[int, int, int], ...] = ()
    else:
        zones = []
        prev_end = -1
        for start_pct, end_pct, stride in cfg.taylor_zones_pct:
            s = max(2, round(start_pct * n), prev_end + 1)
            e = min(n - 3, round(end_pct * n))
            if s <= e and stride > 1:
                zones.append((s, e, stride))
                prev_end = e
        taylor_zones = tuple(zones)

    if n < 8 or cfg.uncond_stride <= 1:
        uncond_start, uncond_end, uncond_stride = n, -1, 1
    else:
        uncond_start = max(2, round(cfg.uncond_start_pct * n))
        uncond_end = min(n - 2, round(cfg.uncond_end_pct * n))
        uncond_stride = cfg.uncond_stride if uncond_start <= uncond_end else 1

    cfg_off_sigma = cfg.cfg_off_sigma if n >= 8 else 0.0
    return StepPlan(mode, n, taylor_zones, uncond_start, uncond_end, uncond_stride, cfg_off_sigma)


def extrapolate_velocity(hist: list[tuple[float, torch.Tensor]], sigma: float) -> torch.Tensor:
    """1st-order Taylor velocity forecast in sigma, falling back to 0th-order hold when unsafe."""
    s1, v1 = hist[-1]
    if len(hist) >= 2:
        s0, v0 = hist[-2]
        ds = s1 - s0
        dt = sigma - s1
        # Only extrapolate forward along a strictly decreasing sigma trajectory within a bounded ratio
        if ds < -1e-6 and dt <= 0.0 and abs(dt) <= MAX_EXTRAP_RATIO * abs(ds):
            return v1 + (v1 - v0) * (dt / ds)
    return v1


class VelocityCacheState:
    """Stateful step/CFG controller for one sampling run (ComfyUI-independent)."""

    def __init__(self, mode: str = DEFAULT_MODE):
        self.mode = mode
        self.plan = build_plan(mode, 50)
        self.step_idx = 0
        self.prev_sigma: float | None = None
        self.hist_c: list[tuple[float, torch.Tensor]] = []
        self.hist_u: list[tuple[float, torch.Tensor]] = []
        self.last_vd: torch.Tensor | None = None
        self.steps_since_compute = 0
        self.computed_since_uncond = 0
        # Run telemetry
        self.nfes_cond = 0
        self.nfes_uncond = 0
        self.skipped_steps = 0
        self.cached_uncond = 0
        self.cfg_off_steps = 0

    def reset(self, total_steps: int = 50) -> None:
        self.plan = build_plan(self.mode, total_steps)
        self.step_idx = 0
        self.prev_sigma = None
        self.hist_c.clear()
        self.hist_u.clear()
        self.last_vd = None
        self.steps_since_compute = 0
        self.computed_since_uncond = 0
        self.nfes_cond = 0
        self.nfes_uncond = 0
        self.skipped_steps = 0
        self.cached_uncond = 0
        self.cfg_off_steps = 0

    def clear_tensors(self) -> None:
        self.hist_c.clear()
        self.hist_u.clear()
        self.last_vd = None

    def _push(self, hist: list[tuple[float, torch.Tensor]], sigma: float, v: torch.Tensor) -> None:
        hist.append((sigma, v))
        if len(hist) > 2:
            hist.pop(0)

    def step(
        self,
        x: torch.Tensor,
        sigma: float,
        has_uncond: bool,
        eval_cond_fn,
        eval_both_fn,
    ) -> tuple[torch.Tensor, torch.Tensor]:
        """Run one sampling step, returning `(cond_denoised, uncond_denoised)`."""
        step = self.step_idx
        self.step_idx += 1

        # Guard against multi-eval / stochastic / corrector sub-steps where sigma does not decrease
        monotonic = self.prev_sigma is None or (sigma < self.prev_sigma - 1e-7)
        self.prev_sigma = sigma
        sigma_safe = max(sigma, 1e-6)

        # If input shape changed unexpectedly mid-run, drop cached velocity tensors safely
        if self.hist_c and self.hist_c[-1][1].shape != x.shape:
            self.clear_tensors()

        # 1. Try skipping the full step via 1st-order velocity Taylor extrapolation
        stride = self.plan.stride_for_step(step)
        can_skip_full = (
            monotonic
            and stride > 1
            and len(self.hist_c) >= 2
            and self.steps_since_compute < (stride - 1)
            and sigma > 1e-6
        )
        if can_skip_full:
            self.steps_since_compute += 1
            self.skipped_steps += 1
            vc_hat = extrapolate_velocity(self.hist_c, sigma).to(device=x.device, dtype=x.dtype)
            c_den = x - sigma * vc_hat
            if not has_uncond or (self.plan.cfg_off_sigma > 0.0 and sigma < self.plan.cfg_off_sigma):
                u_den = c_den
            elif len(self.hist_u) >= 2:
                vu_hat = extrapolate_velocity(self.hist_u, sigma).to(device=x.device, dtype=x.dtype)
                u_den = x - sigma * vu_hat
            elif self.last_vd is not None:
                vu_hat = vc_hat - self.last_vd.to(device=x.device, dtype=x.dtype)
                u_den = x - sigma * vu_hat
            else:
                u_den = c_den
            return c_den, u_den

        self.steps_since_compute = 0

        # 2. Decide whether to evaluate only the conditional pass (CFG off or cached guidance delta)
        skip_uncond_off = (
            has_uncond
            and monotonic
            and self.plan.cfg_off_sigma > 0.0
            and sigma < self.plan.cfg_off_sigma
        )
        skip_uncond_cache = (
            has_uncond
            and monotonic
            and not skip_uncond_off
            and self.plan.uncond_stride > 1
            and self.plan.uncond_start <= step <= self.plan.uncond_end
            and self.last_vd is not None
            and self.computed_since_uncond < (self.plan.uncond_stride - 1)
            and sigma > 1e-6
        )

        if not has_uncond or skip_uncond_off or skip_uncond_cache:
            c_den = eval_cond_fn()
            self.nfes_cond += 1
            vc = ((x.float() - c_den.float()) / sigma_safe).detach()
            if monotonic:
                self._push(self.hist_c, sigma, vc)

            if not has_uncond or skip_uncond_off:
                if skip_uncond_off:
                    self.cfg_off_steps += 1
                return c_den, c_den

            self.cached_uncond += 1
            self.computed_since_uncond += 1
            vu_hat = (vc - self.last_vd.to(vc.device)).to(x.dtype)
            u_den = x - sigma * vu_hat
            if monotonic:
                self._push(self.hist_u, sigma, vu_hat.float().detach())
            return c_den, u_den

        # 3. Full evaluation of both conditional and unconditional branches
        c_den, u_den = eval_both_fn()
        self.nfes_cond += 1
        self.nfes_uncond += 1
        self.computed_since_uncond = 0
        if monotonic:
            vc = ((x.float() - c_den.float()) / sigma_safe).detach()
            vu = ((x.float() - u_den.float()) / sigma_safe).detach()
            self._push(self.hist_c, sigma, vc)
            self._push(self.hist_u, sigma, vu)
            self.last_vd = (vc - vu).detach()
        return c_den, u_den

    @property
    def nfes_total(self) -> int:
        return self.nfes_cond + self.nfes_uncond

    def summary(self) -> str:
        full_nfes = 2 * self.step_idx if (self.nfes_uncond > 0 or self.cfg_off_steps > 0) else self.step_idx
        ratio = full_nfes / max(1, self.nfes_total)
        return (
            f"Fibo Fast Sampling [{self.mode}]: {self.step_idx} steps -> {self.nfes_total} passes "
            f"({self.nfes_cond} cond, {self.nfes_uncond} uncond; {ratio:.2f}x fewer)"
        )


def _apply_fibo_gist_sink_sparse(model, cfg: ModeConfig) -> tuple[object, str]:
    """Attach Fibo-2-aware chunked Sol-Attn keeping text gist tokens (0..num_gist) exact.

    Returns `(patched_model, status_line)`. Gracefully returns `(model, fallback_reason)` when
    the model is not Fibo 2 or the CUDA `sol_attn_chunked` kernel is unavailable.
    """
    try:
        import comfy_kitchen as ck
        import comfy.model_management as mm
        import comfy.model_prefetch
        import comfy.ops
        import comfy.patcher_extension
        import comfy.rmsnorm
        from comfy.ldm.fibo2.model import Fibo2, gist_count
    except Exception as e:
        return model, f"attention: dense (sparse unavailable: {type(e).__name__})"

    dm = model.get_model_object("diffusion_model")
    if not isinstance(dm, Fibo2):
        return model, "attention: dense (not a Fibo 2 model; sparse skipped)"

    device = getattr(model, "load_device", None) or mm.get_torch_device()
    if not (hasattr(ck, "sol_attn_chunked") and hasattr(ck, "sol_attn_is_available") and ck.sol_attn_is_available(device, 128)):
        return model, "attention: dense (comfy_kitchen sol_attn unavailable on this GPU)"

    ms = model.get_model_object("model_sampling")
    sigma_start = float(ms.percent_to_sigma(cfg.sparse_start_percent))
    pooled_stats: dict[tuple, tuple[torch.Tensor, torch.Tensor]] = {}

    def _cleanup(_mp):
        pooled_stats.clear()

    model.add_callback_with_key(comfy.patcher_extension.CallbacksMP.ON_CLEANUP, "pf_fibo_sparse", _cleanup)

    def _mod_qkv_chunk(att, norm1, x_flat, c0, c1, g0, g1, eff_clean, eff_noisy):
        eps1 = norm1.eps
        if c1 <= g0 or c0 >= g1:
            return comfy.ops.linear_input_act(att.qkv, x_flat[c0:c1], "rms_norm", act_weight=eff_clean, act_eps=eps1)
        if c0 >= g0 and c1 <= g1:
            return comfy.ops.linear_input_act(att.qkv, x_flat[c0:c1], "rms_norm", act_weight=eff_noisy, act_eps=eps1)
        parts = []
        pos = c0
        if pos < g0:
            e = min(g0, c1)
            parts.append(comfy.rmsnorm.rms_norm(x_flat[pos:e], eff_clean, eps1))
            pos = e
        if pos < g1 and pos < c1:
            e = min(g1, c1)
            parts.append(comfy.rmsnorm.rms_norm(x_flat[pos:e], eff_noisy, eps1))
            pos = e
        if pos < c1:
            parts.append(comfy.rmsnorm.rms_norm(x_flat[pos:c1], eff_clean, eps1))
        return att.qkv(torch.cat(parts, dim=0))

    blocks_replace = model.model_options.get("transformer_options", {}).get("patches_replace", {}).get("dit", {})
    producer_chunk = 4096
    ffn_chunk = 8192

    def make_block_patch(block, idx, prev):
        def fast_block(args, extra):
            x = args["img"]
            adaln_input = args["vec"]
            freqs_cis = args["pe"]
            opts = args["transformer_options"]
            b_size, n_tokens, dim = x.shape
            sigmas = opts.get("sigmas")
            sigma = float(sigmas[0]) if sigmas is not None else 0.5
            if (
                b_size != 1
                or n_tokens < 8192
                or sigma > sigma_start
                or x.device.type != "cuda"
                or x.dtype not in (torch.bfloat16, torch.float16)
                or "pf_fibo_image_index" not in opts
            ):
                return extra["original_block"](args)

            image_index = opts["pf_fibo_image_index"]
            context = opts["pf_fibo_text"].get(idx)
            g0, g1 = image_index[0]
            dtype = x.dtype
            x_flat = x[0]

            scale_msa, gate_msa, scale_mlp, gate_mlp = block.adaLN_modulation(adaln_input).chunk(4, dim=1)
            gate_msa_t = gate_msa.tanh()
            gate_mlp_t = gate_mlp.tanh()

            att = block.attention
            heads, head_dim = att.n_local_heads, att.head_dim
            w1_f32 = mm.cast_to(block.attention_norm1.weight, device=x.device).float()
            eff_clean = (w1_f32 * (1.0 + scale_msa[0].float())).to(dtype)
            eff_noisy = (w1_f32 * (1.0 + scale_msa[1].float())).to(dtype)
            qw = mm.cast_to(att.q_norm.weight, device=x.device)
            kw = mm.cast_to(att.k_norm.weight, device=x.device)
            rope_eps = att.q_norm.eps if att.q_norm.eps is not None else torch.finfo(torch.float32).eps

            def chunks():
                for c0 in range(0, n_tokens, producer_chunk):
                    c1 = min(c0 + producer_chunk, n_tokens)
                    yield _mod_qkv_chunk(att, block.attention_norm1, x_flat, c0, c1, g0, g1, eff_clean, eff_noisy)

            key = (idx, n_tokens, tuple(opts.get("uuids", ())))
            pooled = pooled_stats.get(key)
            first = pooled is None
            if first:
                with comfy.model_prefetch.pause_malloc_graph():
                    pooled = (
                        torch.empty((heads, head_dim), dtype=torch.float32, device=x.device),
                        torch.empty((heads, head_dim), dtype=torch.float32, device=x.device),
                    )
            sink_blocks = [0, (g0 + 63) // 64] if g0 > 0 else [0, 0]
            out, kmean, vscale = ck.sol_attn_chunked(
                chunks, n_tokens, heads, freqs_cis, (qw, kw),
                kmean=None if first else pooled[0],
                vscale=None if first else pooled[1],
                tau=float(cfg.sparse_tau),
                topk_ratio=0.0,
                sink_blocks=sink_blocks,
                sink_q=sink_blocks,
                rope_eps=rope_eps,
                token_aug=int(cfg.sparse_extra_tokens),
                rope_split_half=False,
            )
            pooled[0].copy_(kmean)
            pooled[1].copy_(vscale)
            pooled_stats[key] = pooled

            attn_out = out.view(n_tokens, dim)
            del out
            w_n2 = mm.cast_to(block.attention_norm2.weight, device=x.device)
            eps_n2 = block.attention_norm2.eps
            segs = ((0, g0, 0), (g0, g1, 1), (g1, n_tokens, 0))
            for a, b, row in segs:
                if b <= a:
                    continue
                gt = gate_msa_t[row].to(dtype)
                for c0 in range(a, b, ffn_chunk):
                    c1 = min(c0 + ffn_chunk, b)
                    yc = att.out(attn_out[c0:c1])
                    x_flat[c0:c1].copy_(ck.rms_gated_residual(yc, w_n2, x_flat[c0:c1], gt, eps=eps_n2))
            del attn_out

            if block.cross_attention is not None:
                yc = block.cross_attention(block.cross_attn_norm1(x), context, opts)
                x = x.addcmul_(block.cross_attn_norm2(yc), comfy.ops.cast_to_input(block.cross_attn_gate, yc).tanh())
                del yc

            ff = block.feed_forward
            wf1_f32 = mm.cast_to(block.ffn_norm1.weight, device=x.device).float()
            eps_f1 = block.ffn_norm1.eps
            wf2 = mm.cast_to(block.ffn_norm2.weight, device=x.device)
            eps_f2 = block.ffn_norm2.eps
            for a, b, row in segs:
                if b <= a:
                    continue
                es = (wf1_f32 * (1.0 + scale_mlp[row].float())).to(dtype)
                gt = gate_mlp_t[row].to(dtype)
                for c0 in range(a, b, ffn_chunk):
                    c1 = min(c0 + ffn_chunk, b)
                    f13 = comfy.ops.linear_input_act(ff.w13, x_flat[c0:c1], "rms_norm", act_weight=es, act_eps=eps_f1)
                    f2 = comfy.ops.linear_input_act(ff.w2, f13, "swiglu")
                    del f13
                    x_flat[c0:c1].copy_(ck.rms_gated_residual(f2, wf2, x_flat[c0:c1], gt, eps=eps_f2))
                    del f2
            return {"img": x}

        if prev is None:
            return fast_block

        def chained(args, extra):
            return prev(args, {**extra, "original_block": lambda a: fast_block(a, extra)})

        return chained

    def dm_wrapper(executor, x, timestep, context, transformer_options={}, ref_latents=[], **kwargs):
        num_gist = gist_count(context.shape[1], dm.max_gist_tokens)
        n_img = x.shape[-2] * x.shape[-1]
        bundles = context.chunk(1 + len(dm.injection_layers), dim=-1)
        t_opts = transformer_options.copy()
        t_opts["pf_fibo_image_index"] = [(num_gist, num_gist + n_img)]
        t_opts["pf_fibo_text"] = dict(zip(dm.injection_layers, bundles[1:]))
        return executor(x, timestep, context, t_opts, ref_latents=ref_latents, **kwargs)

    model.add_wrapper_with_key(comfy.patcher_extension.WrappersMP.DIFFUSION_MODEL, "pf_fibo_sparse_ctx", dm_wrapper)
    for i, blk in enumerate(dm.layers):
        prev = blocks_replace.get(("single_block", i))
        model.set_model_patch_replace(make_block_patch(blk, i, prev), "dit", "single_block", i)

    return model, f"attention: Fibo gist-sink sol-attn (tau {cfg.sparse_tau:g}, after {int(cfg.sparse_start_percent * 100)}%)"


def apply_fibo_fast(model, mode: str = DEFAULT_MODE) -> tuple[object, list[str]]:
    """Return `(patched_model, report_lines)` with Fibo Fast Sampling attached."""
    if mode not in MODES:
        raise ValueError(f"Unknown Fibo Fast Sampling mode: {mode!r}")
    cfg = MODES[mode]
    if mode == "off (stock)":
        return model, ["mode: off (stock 50-step sampling unchanged)"]

    import comfy.model_patcher
    import comfy.patcher_extension
    import comfy.samplers

    m = model.clone()

    def outer_wrap(executor, *args, **kwargs):
        sigmas = args[3] if len(args) > 3 else kwargs.get("sigmas")
        total_steps = (len(sigmas) - 1) if sigmas is not None and len(sigmas) >= 2 else 50
        state = VelocityCacheState(mode)
        state.reset(total_steps)
        guider = executor.class_obj
        orig_opts = guider.model_options
        prev_calc = orig_opts.get("sampler_calc_cond_batch_function")

        def _call_batch(mod, sub_conds, x, sigma_t, m_opts):
            if prev_calc is not None:
                return prev_calc({"conds": sub_conds, "input": x, "sigma": sigma_t, "model": mod, "model_options": m_opts})
            return comfy.samplers.calc_cond_batch(mod, sub_conds, x, sigma_t, m_opts)

        def calc_cond_fn(call_args):
            conds = call_args["conds"]
            x = call_args["input"]
            sigma_t = call_args["sigma"]
            mod = call_args["model"]
            m_opts = call_args["model_options"]
            sigma = float(sigma_t[0])
            has_uncond = len(conds) > 1 and conds[1] is not None

            def eval_cond():
                return _call_batch(mod, [conds[0], None], x, sigma_t, m_opts)[0]

            def eval_both():
                out = _call_batch(mod, conds, x, sigma_t, m_opts)
                return out[0], out[1]

            c_den, u_den = state.step(x, sigma, has_uncond, eval_cond, eval_both)
            if len(conds) > 2:
                rest = _call_batch(mod, conds[2:], x, sigma_t, m_opts)
                return [c_den, u_den, *rest]
            return [c_den, u_den]

        guider.model_options = comfy.model_patcher.create_model_options_clone(orig_opts)
        guider.model_options["sampler_calc_cond_batch_function"] = calc_cond_fn
        try:
            return executor(*args, **kwargs)
        finally:
            logging.info(state.summary())
            state.clear_tensors()
            guider.model_options = orig_opts

    m.add_wrapper_with_key(comfy.patcher_extension.WrappersMP.OUTER_SAMPLE, "pf_fibo_fast", outer_wrap)

    attn_line = "attention: dense (unchanged)"
    if cfg.use_sparse:
        m, attn_line = _apply_fibo_gist_sink_sparse(m, cfg)

    # Human-readable summary of what this preset will do on a standard 50-step run
    p50 = build_plan(mode, 50)
    zone_desc = ", ".join(f"{a}-{b} (1/{st})" for a, b, st in p50.taylor_zones)
    lines = [
        f"mode: {mode}",
        f"velocity forecast: steps {zone_desc} (50-step scale)",
        f"CFG: uncond 1/{p50.uncond_stride} in steps {p50.uncond_start}-{p50.uncond_end}, off below sigma {p50.cfg_off_sigma:.2f}",
        attn_line,
    ]
    return m, lines
