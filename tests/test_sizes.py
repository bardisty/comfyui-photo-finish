import math
import sys
from contextlib import nullcontext
from types import SimpleNamespace as NS

import pytest
from hypothesis import given, strategies as st

from photo_finish import claude_llm, delivery

DIM = st.integers(1, 30000)


@given(DIM, DIM, st.none() | st.floats(0.05, 4))
def test_claude_gets_an_image_within_its_limits(w, h, megapixels):
    fw, fh = claude_llm.fit(w, h, megapixels)
    assert fw >= 28 and fh >= 28
    assert -(-fw // 28) * -(-fh // 28) <= claude_llm.MAX_PATCHES
    assert max(fw, fh) <= max(claude_llm.LONG_SIDE, 28)
    assert fw <= max(w, 28) and fh <= max(h, 28)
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
    bot.ask("", "yes or no?", image=object(), megapixels=1.0)
    assert bot.image_size == claude_llm.fit(4000, 3000, 2.0)


def test_claude_report_counts_and_prices_cached_input(monkeypatch):
    usage = iter([{"input": 2900, "written": 1300, "cached": 0, "output": 1600},
                  {"input": 900, "written": 0, "cached": 1300, "output": 10}])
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
    cost = ((2900 + 1300 * 1.25 + 900 + 1300 * 0.05) * p_in + 1610 * p_out) / 1e6
    assert f"about ${cost:.3f}" in bot.summary()


def test_model_specific_cache_read_prices(monkeypatch):
    def cached(*args, **kwargs):
        return "ok"

    cached.last = {"cached": 1_000_000}
    monkeypatch.setattr(claude_llm, "ask", cached)
    for model, rate in [("claude-fable-5-2", 0.20), ("claude-opus-5-6", 0.20), ("claude-opus-5-5", 0.20),
                        ("claude-sonnet-5-6", 0.10), ("claude-sonnet-5-5", 0.10), ("claude-opus-5", 0.50)]:
        session = claude_llm.Session(model, "medium")
        session.ask("system", "caption")
        assert f"about ${rate:.3f}" in session.summary()


def test_every_listed_model_has_a_price():
    assert set(claude_llm.PRICES) == set(claude_llm.MODELS)
    assert claude_llm.DEFAULT_MODEL in claude_llm.MODELS
    assert claude_llm.FALLBACK_MODELS >= {"claude-opus-5-6", "claude-sonnet-5-6"}


@pytest.fixture
def claude(monkeypatch):
    """ask() against scripted replies: each is (stop reason, text). Returns the requests it sent."""
    def start(*replies):
        replies, sent = iter(replies), []

        def stream(**request):
            sent.append(request)
            stop, text = next(replies)
            usage = NS(input_tokens=1000, cache_creation_input_tokens=None, cache_read_input_tokens=200, output_tokens=50)
            msg = NS(stop_reason=stop, stop_details=None, model=request["model"], usage=usage, content=[NS(type="text", text=text)])
            return nullcontext(NS(get_final_message=lambda: msg))

        errors = ("Authentication", "PermissionDenied", "NotFound", "RateLimit", "BadRequest", "APIStatus", "APIConnection")
        monkeypatch.setitem(sys.modules, "anthropic", NS(**{f"{name}Error": type(name, (Exception,), {}) for name in errors}))
        monkeypatch.setattr(claude_llm, "key_file_path", lambda: "anthropic_api_key.txt")
        monkeypatch.setattr(claude_llm, "client", lambda: NS(beta=NS(messages=NS(stream=stream))))
        return sent
    return start


def test_a_reply_that_misses_the_schema_is_asked_for_again(claude):
    sent = claude(("schema_enforcement_failed", '{"short_desc'), ("end_turn", '{"short_description": "A dog."}'))
    bot = claude_llm.Session("claude-opus-5-6", "medium")
    assert bot.ask("system", "caption", schema=claude_llm.FIBO_CAPTION) == '{"short_description": "A dog."}'
    assert len(sent) == 2 and sent[0] == sent[1]
    assert sent[0]["model"] == "claude-opus-5-6" and sent[0]["fallbacks"] == "default"
    assert bot.tokens_in == 2400 and bot.tokens_out == 100   # both replies are billed


def test_a_schema_that_keeps_failing_stops_the_run(claude):
    sent = claude(*[("schema_enforcement_failed", "")] * 3)
    with pytest.raises(claude_llm.ClaudeError, match="claude-sonnet-5-6 replied twice"):
        claude_llm.ask("system", "caption", model="claude-sonnet-5-6", schema=claude_llm.FIBO_CAPTION)
    assert len(sent) == 2


def test_other_replies_are_not_asked_for_again(claude):
    sent = claude(("end_turn", "yes"), ("refusal", ""))
    assert claude_llm.ask("", "yes or no?") == "yes" and len(sent) == 1
    with pytest.raises(claude_llm.ClaudeError, match="declined"):
        claude_llm.ask("", "yes or no?")
    assert len(sent) == 2


def test_a_key_file_in_another_encoding_is_named(tmp_path, monkeypatch):
    # Windows PowerShell 5.1 writes UTF-16 for `key > anthropic_api_key.txt`
    path = tmp_path / claude_llm.KEY_FILE
    monkeypatch.setattr(claude_llm, "key_file_path", lambda: str(path))
    assert claude_llm._file_key() is None
    path.write_text("sk-test\n", encoding="utf-16")
    with pytest.raises(claude_llm.ClaudeError, match=claude_llm.KEY_FILE):
        claude_llm._file_key()
    path.write_text("sk-test\n", encoding="utf-8-sig")
    assert claude_llm._file_key() == "sk-test"
