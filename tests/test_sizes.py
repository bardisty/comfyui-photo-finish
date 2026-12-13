import math

from hypothesis import given, strategies as st

from photo_finish import claude_llm, delivery

DIM = st.integers(1, 30000)


@given(DIM, DIM, st.none() | st.floats(0.05, 4))
def test_claude_gets_an_image_within_its_limits(w, h, megapixels):
    fw, fh = claude_llm.fit(w, h, megapixels)
    assert fw >= 28 and fh >= 28
    assert -(-fw // 28) * -(-fh // 28) <= claude_llm.MAX_PATCHES
    assert max(fw, fh) <= max(claude_llm.LONG_SIDE, 28)
    assert fw <= max(w, 28) and fh <= max(h, 28)                  # never enlarged, except up to the minimum
    if megapixels and min(fw, fh) > 28:   # a side raised to the 28 px minimum can push a sliver over the budget
        assert fw * fh <= megapixels * 1024 * 1024 + fw + fh            # + rounding to whole pixels
    if min(fw, fh) > 100 and min(w, h) > 100:
        assert math.isclose(fw / fh, w / h, rel_tol=0.03)


@given(DIM, DIM, st.integers(16, 8192))
def test_web_export_size_is_even_and_fits_the_long_side(w, h, long_side):
    fw, fh = delivery.fit(w, h, long_side)
    assert fw % 2 == 0 and fh % 2 == 0 and fw >= 2 and fh >= 2
    assert abs(max(fw, fh) - long_side) <= 1
    if min(fw, fh) > 100:
        assert math.isclose(fw / fh, w / h, rel_tol=0.03)


def test_claude_report_names_the_largest_image_sent(monkeypatch):
    def fake_ask(system, user, image, model, effort, schema, megapixels=None):
        claude_llm.image_block.last = claude_llm.fit(4000, 3000, megapixels)
        return "yes"
    fake_ask.last = {}
    monkeypatch.setattr(claude_llm, "ask", fake_ask)
    bot = claude_llm.Session("claude-opus-5-5", "medium")
    bot.ask("", "caption", image=object(), megapixels=2.0)
    bot.ask("", "yes or no?", image=object(), megapixels=1.0)  # a later, smaller yes/no check
    assert bot.image_size == claude_llm.fit(4000, 3000, 2.0)


def test_claude_report_counts_and_prices_cached_input(monkeypatch):
    usage = iter([{"input": 2900, "written": 1300, "cached": 0, "output": 1600},    # first call writes the cache
                  {"input": 900, "written": 0, "cached": 1300, "output": 10}])      # a later call reads it
    def fake_ask(system, user, image, model, effort, schema, megapixels=None):
        fake_ask.last = next(usage)
        return "ok"
    fake_ask.last = {}
    monkeypatch.setattr(claude_llm, "ask", fake_ask)
    bot = claude_llm.Session("claude-opus-5-5", "medium")
    bot.ask("system", "caption")
    bot.ask("system", "yes or no?")
    assert bot.tokens_in == 2900 + 1300 + 900 + 1300
    p_in, p_out = claude_llm.PRICES["claude-opus-5-5"]
    cost = ((2900 + 1300 * 1.25 + 900 + 1300 * 0.1) * p_in + 1610 * p_out) / 1e6
    assert f"about ${cost:.3f}" in bot.summary()
