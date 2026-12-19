import math

from hypothesis import given, strategies as st
import pytest
import torch

from photo_finish import fibo_fast


def fibo_sigmas(steps: int, shift: float = 1.15) -> list[float]:
    """Exact ModelSamplingFlux(shift=1.15) + simple scheduler sigmas for `steps` steps."""
    e = math.exp(shift)
    full = [e / (e + (1.0 / ((i + 1) / 1000.0) - 1.0)) for i in range(1000)]
    ss = len(full) / steps
    return [full[-(1 + int(i * ss))] for i in range(steps)]


def test_50_step_pass_counts_match_benchmarked_schedules():
    sigs = fibo_sigmas(50)
    x = torch.zeros(1, 4, 8, 8)

    for mode, expected_cond, expected_uncond in [
        ("balanced (~2.6x, lossless)", 27, 12),
        ("strict (~2.0x, lossless)", 34, 16),
        ("fast (~3.5x, sparse attention)", 27, 12),
        ("off (stock)", 50, 50),
    ]:
        st_obj = fibo_fast.VelocityCacheState(mode)
        st_obj.reset(50)
        for s in sigs:
            c, u = st_obj.step(x, s, True, lambda: x.clone(), lambda: (x.clone(), x.clone()))
            assert c.shape == x.shape and u.shape == x.shape
        assert st_obj.nfes_cond == expected_cond, (mode, st_obj.nfes_cond)
        assert st_obj.nfes_uncond == expected_uncond, (mode, st_obj.nfes_uncond)


@given(
    st.floats(-3.0, 3.0, allow_nan=False, allow_infinity=False),
    st.floats(-3.0, 3.0, allow_nan=False, allow_infinity=False),
    st.floats(-2.0, 2.0, allow_nan=False, allow_infinity=False),
    st.sampled_from(["balanced (~2.6x, lossless)", "strict (~2.0x, lossless)"]),
)
def test_exact_on_linear_velocity_with_constant_guidance_delta(a, b, delta, mode):
    """When v_cond(sigma) = a + b*sigma and v_cond - v_uncond = delta is constant,
    1st-order Taylor forecasting and uncond-delta caching recover exact denoised outputs
    on every skipped and cached step above cfg_off_sigma."""
    sigs = fibo_sigmas(50)
    x = torch.full((1, 2, 4, 4), 0.5)
    st_obj = fibo_fast.VelocityCacheState(mode)
    st_obj.reset(50)
    cfg_off = st_obj.plan.cfg_off_sigma

    for s in sigs:
        vc_true = torch.full_like(x, a + b * s)
        vu_true = vc_true - delta
        c_true = x - s * vc_true
        u_true = x - s * vu_true

        c, u = st_obj.step(x, s, True, lambda c_t=c_true: c_t, lambda c_t=c_true, u_t=u_true: (c_t, u_t))
        assert torch.allclose(c, c_true, atol=1e-4, rtol=1e-4)
        if s >= cfg_off:
            assert torch.allclose(u, u_true, atol=1e-4, rtol=1e-4)
        else:
            assert torch.allclose(u, c_true, atol=1e-4, rtol=1e-4)


@given(
    st.sampled_from(list(fibo_fast.MODES)),
    st.integers(1, 120),
    st.booleans(),
)
def test_any_step_count_runs_safely_and_never_skips_endpoints(mode, total_steps, has_uncond):
    sigs = fibo_sigmas(total_steps)
    x = torch.randn(1, 2, 4, 4)
    st_obj = fibo_fast.VelocityCacheState(mode)
    st_obj.reset(total_steps)

    evaluated_steps = []
    for i, s in enumerate(sigs):
        def eval_c(step=i):
            evaluated_steps.append(step)
            return x * 0.5

        def eval_b(step=i):
            evaluated_steps.append(step)
            return x * 0.5, x * 0.4

        c, u = st_obj.step(x, s, has_uncond, eval_c, eval_b)
        assert torch.isfinite(c).all() and torch.isfinite(u).all()
        if not has_uncond:
            assert torch.equal(c, u)

    assert 0 in evaluated_steps
    assert (total_steps - 1) in evaluated_steps
    if total_steps >= 2:
        assert 1 in evaluated_steps
    assert st_obj.nfes_cond >= 1
    if not has_uncond:
        assert st_obj.nfes_uncond == 0
    if mode == "off (stock)":
        assert st_obj.nfes_cond == total_steps
        assert st_obj.nfes_uncond == (total_steps if has_uncond else 0)
        assert st_obj.skipped_steps == 0


def test_non_monotonic_sigma_substeps_never_skip():
    """Higher-order / stochastic samplers (e.g. Heun, ancestral) may call calc_cond_batch
    at non-decreasing sigmas; those sub-steps must evaluate freshly rather than extrapolate."""
    st_obj = fibo_fast.VelocityCacheState("balanced (~2.6x, lossless)")
    st_obj.reset(50)
    x = torch.randn(1, 2, 4, 4)
    sigs = fibo_sigmas(50)

    for i in range(10):
        st_obj.step(x, sigs[i], True, lambda: x.clone(), lambda: (x.clone(), x.clone()))

    before_c, before_u = st_obj.nfes_cond, st_obj.nfes_uncond
    st_obj.step(x, sigs[9], True, lambda: x.clone(), lambda: (x.clone(), x.clone()))
    st_obj.step(x, sigs[8], True, lambda: x.clone(), lambda: (x.clone(), x.clone()))
    assert st_obj.nfes_cond == before_c + 2
    assert st_obj.nfes_uncond == before_u + 2


def test_shape_change_and_reset_cleanly_drop_stale_cache():
    st_obj = fibo_fast.VelocityCacheState("balanced (~2.6x, lossless)")
    st_obj.reset(50)
    sigs = fibo_sigmas(50)
    x1 = torch.randn(1, 4, 8, 8)
    x2 = torch.randn(1, 4, 12, 10)

    for i in range(8):
        st_obj.step(x1, sigs[i], True, lambda: x1.clone(), lambda: (x1.clone(), x1.clone()))
    assert st_obj.hist_c

    c, u = st_obj.step(x2, sigs[8], True, lambda: x2.clone(), lambda: (x2.clone(), x2.clone()))
    assert c.shape == x2.shape and u.shape == x2.shape

    st_obj.reset(50)
    assert st_obj.hist_c == [] and st_obj.hist_u == [] and st_obj.last_vd is None
    assert st_obj.nfes_total == 0


def test_unknown_mode_raises():
    with pytest.raises(ValueError, match="Unknown Fibo Fast Sampling mode"):
        fibo_fast.build_plan("turbo_ultra", 50)
    with pytest.raises(ValueError, match="Unknown Fibo Fast Sampling mode"):
        fibo_fast.apply_fibo_fast(object(), "turbo_ultra")


@pytest.mark.parametrize("mode", [mode for mode in fibo_fast.MODES if mode != "off (stock)"])
def test_preset_report_describes_relative_schedule(mode):
    cfg = fibo_fast.MODES[mode]
    report = "\n".join(fibo_fast._preset_report(mode, "attention: dense"))
    assert "KSampler" in report
    assert "50-step" not in report
    assert "12+ steps" in report and "8+ steps" in report
    for start, end, stride in cfg.taylor_zones_pct:
        assert f"{start:.0%}–{end:.0%} (compute 1 in {stride})" in report
    assert f"{cfg.uncond_start_pct:.0%} to {cfg.uncond_end_pct:.0%}" in report


def test_off_mode_is_pure_passthrough():
    sentinel = object()
    model_out, lines = fibo_fast.apply_fibo_fast(sentinel, "off (stock)")
    assert model_out is sentinel
    assert any("off" in line for line in lines)
    assert "50-step" not in "\n".join(lines)


def test_extrapolate_velocity_falls_back_on_oversized_jump():
    v0 = torch.zeros(1, 2, 2, 2)
    v1 = torch.ones(1, 2, 2, 2)
    # Normal step ds = -0.05, dt = -0.05 -> linear forecast gives 2.0
    out_ok = fibo_fast.extrapolate_velocity([(0.80, v0), (0.75, v1)], 0.70)
    assert torch.allclose(out_ok, torch.full_like(v1, 2.0))
    # Huge jump ds = -0.01, dt = -0.20 (ratio 20 > MAX_EXTRAP_RATIO) -> safe 0th-order hold v1
    out_clamped = fibo_fast.extrapolate_velocity([(0.80, v0), (0.79, v1)], 0.59)
    assert torch.equal(out_clamped, v1)


def test_summary_reports_counts_and_ratio():
    st_obj = fibo_fast.VelocityCacheState("balanced (~2.6x, lossless)")
    st_obj.reset(50)
    x = torch.zeros(1, 4, 4, 4)
    for s in fibo_sigmas(50):
        st_obj.step(x, s, True, lambda: x.clone(), lambda: (x.clone(), x.clone()))
    msg = st_obj.summary()
    assert "50 steps -> 39 passes" in msg
    assert "27 cond, 12 uncond" in msg
