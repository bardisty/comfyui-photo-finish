import json

from hypothesis import given, strategies as st

from photo_finish import caption as cap

# words the cleanup acts on, mixed with ordinary ones, so generated sentences hit its rules often
WORDS = ["a", "the", "woman", "man", "children", "dog", "backdrop", "gray", "plain", "light", "dark", "sky", "is", "of",
         "and", "with", "softly", "slightly", "very", "blurry", "out-of-focus", "out of focus", "faded", "grainy",
         "overexposed", "vignetting", "light leak", "sepia", "black and white", "scratched", "restored", "colorized",
         "Joyful", "smiling", "wears", "a coat", ",", "in the background"]
SENTENCE = st.lists(st.sampled_from(WORDS), min_size=1, max_size=10).map(" ".join).flatmap(
    lambda s: st.sampled_from([".", "!", "?", ";", ""]).map(lambda p: s + p))
PROSE = st.one_of(st.text(), st.lists(SENTENCE, min_size=1, max_size=4).map(" ".join))

JSON = st.recursive(st.none() | st.booleans() | st.integers() | st.floats(allow_nan=False) | PROSE,
                    lambda inner: st.lists(inner, max_size=4) | st.dictionaries(st.text(max_size=8), inner, max_size=4),
                    max_leaves=20)
FIELDS = list(cap.KEYS) + list(cap.OBJECT_KEYS)
OBJECT = st.dictionaries(st.sampled_from(cap.OBJECT_KEYS), PROSE | JSON, max_size=6)
CAPTION = st.dictionaries(st.sampled_from(FIELDS) | st.text(max_size=8),
                          PROSE | JSON | st.lists(OBJECT | JSON, max_size=5) |
                          st.dictionaries(st.sampled_from(sum((k for k in cap.KEYS.values() if isinstance(k, tuple)), ())),
                                          PROSE | JSON, max_size=4),
                          max_size=10)


def strings(v):
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for x in v.values():
            yield from strings(x)
    elif isinstance(v, list):
        for x in v:
            yield from strings(x)


@given(st.text())
def test_parse_never_raises(text):
    assert cap.parse(text) is None or isinstance(cap.parse(text), dict)


@given(st.dictionaries(st.text(), JSON), st.text(alphabet="abc .\n"), st.booleans())
def test_parse_finds_the_json_in_a_reply(d, prose, fenced):
    body = json.dumps(d)
    assert cap.parse(f"```json\n{body}\n```" if fenced else f"{prose.replace('{', '')}{body}") == d


@given(PROSE)
def test_cleaned_text_never_mentions_damage_or_the_edit(text):
    out = cap._clean_text(text)
    assert not cap.DAMAGE_OR_EDIT.search(out) and not cap.QUALITY.search(out)


@given(SENTENCE)
def test_stripped_sentence_is_whole_or_gone(sentence):
    out = cap._strip_quality_words(sentence)
    if not cap.QUALITY.search(sentence):
        assert out == sentence
    elif out:
        assert out[-1] in ".!?;" and not cap.QUALITY.search(out)
        assert not cap.DANGLING.search(out[:-1])


@given(CAPTION, st.booleans(), st.none() | st.integers(0, 3))
def test_sanitize_keeps_the_schema_and_drops_damage(caption, portrait, max_people):
    out = cap.sanitize(caption, portrait, max_people)
    assert set(out) <= set(cap.KEYS) | {"style_medium", "artistic_style"}
    assert out["style_medium"] == "photograph" and out["artistic_style"] == "realistic"
    assert not any(cap.DAMAGE_OR_EDIT.search(s) for s in strings(out))
    for obj in out.get("objects", []):
        assert set(obj) <= set(cap.OBJECT_KEYS) and obj["description"]
    people = [o for o in out.get("objects", [])
              if any(k in o for k in ("pose", "expression", "clothing", "gender"))
              or cap.PEOPLE_OR_ANIMALS.search(o["description"])]
    if not portrait:
        assert not people
    elif max_people is not None:
        assert len(people) <= max_people


@given(CAPTION, st.booleans(), st.sampled_from([r"\bdog\w*", r"\b(?:coat|sky)\b", r"\bwom[ae]n\b"]))
def test_drop_mentions_leaves_no_mention(caption, portrait, pattern):
    import re
    out = cap.drop_mentions(cap.sanitize(caption, portrait), pattern)
    rx = re.compile(pattern, re.I)
    for key, v in out.items():
        if key not in ("style_medium", "artistic_style"):
            assert not any(rx.search(s) for s in strings(v))


def test_black_and_white_prompts_ask_for_tones_not_colors():
    import re
    for color, bw in ((cap.PORTRAIT, cap.PORTRAIT_BW), (cap.SCENE, cap.SCENE_BW)):
        assert "black-and-white photograph" in bw and "true-to-life color" not in bw
        assert "Tone:" in bw and "- Color:" not in bw
        # what's left of "color" only forbids it ("no color names at all", "never a color", "color casts")
        assert not re.search(r"\b(?:blue|green|brown|navy|pink|cream)\b", bw)
        assert len(bw) < len(color)
    assert "keep it black and white" in cap.INSTRUCTION_BW and "colorize" not in cap.INSTRUCTION_BW


def test_built_in_instructions_follow_the_output_and_edited_ones_stay():
    for text in (cap.INSTRUCTION, cap.INSTRUCTION_BW, "  " + cap.INSTRUCTION_BW + "\n"):
        assert cap.instruction_for(text, bw=True) == (cap.INSTRUCTION_BW, False)
        assert cap.instruction_for(text, bw=False) == (cap.INSTRUCTION, False)
    mine = cap.INSTRUCTION_BW + " Keep the photographer's stamp."
    assert cap.instruction_for(mine, bw=False) == (mine, True)
    assert cap.instruction_for(mine, bw=True) == (mine, True)


@given(PROSE)
def test_black_and_white_cleanup_still_drops_damage_and_the_edit(text):
    out = cap._clean_text(text, bw=True)
    assert not cap.DAMAGE_OR_EDIT_BW.search(out) and not cap.QUALITY.search(out)


def test_a_black_and_white_caption_may_say_so():
    s = "A black-and-white studio portrait of a family. The backdrop is scratched."
    assert cap._clean_text(s, bw=True) == "A black-and-white studio portrait of a family."
    assert cap._clean_text(s) == ""


@given(CAPTION, st.booleans())
def test_black_and_white_sanitize_keeps_the_schema_and_drops_damage(caption, portrait):
    out = cap.sanitize(caption, portrait, bw=True)
    assert set(out) <= set(cap.KEYS) | {"style_medium", "artistic_style"}
    assert not any(cap.DAMAGE_OR_EDIT_BW.search(s) for s in strings(out))


def test_a_later_clause_with_a_print_quality_word_goes_whole():
    assert cap._strip_quality_words("Shallow depth of field, with the background softly blurred.") == "Shallow depth of field."
    assert cap._strip_quality_words("A plain light backdrop, the lower part of the portrait fading gently into white "
                                    "as the photographer printed it.") == "A plain light backdrop."
    assert cap._strip_quality_words("A grainy photograph of two women.") == "A photograph of two women."
    assert cap._strip_quality_words("A plain light gray backdrop, softly out of focus.") == "A plain light gray backdrop."


def test_a_person_is_never_dropped_for_a_mention():
    caption = {"short_description": "Two women by a studio backdrop.",
               "objects": [{"description": "A young woman with dark hair in soft waves.", "clothing": "A leaf-print dress.",
                            "pose": "Seated, an arm on her friend's shoulder."},
                           {"description": "A painted lake with soft waves behind them.", "location": "background"}]}
    out = cap.drop_mentions(caption, r"\bwaves?\b")
    assert len(out["objects"]) == 1 and out["objects"][0]["clothing"] == "A leaf-print dress."
    assert "waves" not in json.dumps(out)


def test_hair_and_light_are_not_water():
    from photo_finish import scene
    pattern = scene.VERIFY["water"][0]
    import re
    for phrase in ("dark hair in soft finger waves", "a pool of warm light", "a stream of sunlight"):
        assert not re.search(pattern, phrase)
    for phrase in ("a calm lake", "the sea at dusk", "clear water"):
        assert re.search(pattern, phrase)


def test_an_extended_photo_leaves_writing_out_of_the_caption():
    for prompt in (cap.PORTRAIT, cap.SCENE, cap.PORTRAIT_BW, cap.SCENE_BW):
        out, changed = cap.without_writing(prompt)
        assert changed and cap.NO_WRITING in out
        assert not any(rule in out for rule in cap.WRITING_RULES)
        assert out.replace(cap.NO_WRITING, "") == prompt.replace(next(r for r in cap.WRITING_RULES if r in prompt), "")
    edited = "Describe the photo. Mention any writing on it."
    assert cap.without_writing(edited) == (edited, False)
