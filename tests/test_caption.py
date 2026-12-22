import json
import re

import pytest
from hypothesis import given, strategies as st

from photo_finish import caption as cap

# words the cleanup acts on, mixed with ordinary ones, so generated sentences hit its rules often
WORDS = ["a", "the", "woman", "man", "children", "dog", "backdrop", "gray", "plain", "light", "dark", "sky", "is", "of",
         "and", "with", "softly", "slightly", "very", "blurry", "out-of-focus", "out of focus", "faded", "grainy",
         "overexposed", "vignetting", "light leak", "sepia", "black and white", "scratched", "restored", "colorized",
         "Joyful", "smiling", "wears", "a coat", ",", "in the background", "not", "no", "neither", "nor", "partially", "overall"]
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


def words(text):
    return re.findall(r"\w+", text.lower())


def is_subsequence(short, long):
    rest = iter(long)
    return all(word in rest for word in short)


# Words about the scene. Whatever surrounds them, the cleanup must not lose one.
SCENE_WORDS = {"woman", "man", "children", "dog", "plain", "sky", "joyful", "smiling", "wears", "coat"}


@given(SENTENCE, st.booleans(), st.booleans())
def test_cleanup_only_deletes_and_never_a_word_about_the_scene(sentence, bw, detail):
    out = words(cap._clean_text(sentence, bw, detail))
    assert [w for w in out if w in SCENE_WORDS] == [w for w in words(sentence) if w in SCENE_WORDS]
    articles = {"a", "an"}
    assert is_subsequence([w for w in out if w not in articles], [w for w in words(sentence) if w not in articles])


@given(PROSE, st.booleans(), st.booleans())
def test_cleaning_twice_changes_nothing_more(text, bw, detail):
    once = cap._clean_text(text, bw, detail)
    assert cap._clean_text(once, bw, detail) == once


@given(st.sampled_from(["no blur, noise or grain", "no haze, fog or clouds", "no scratches, no dust and no stains",
                        "no overexposed highlights", "no blurred people", "nothing that isn't blurred",
                        "free of dust, scratches and other damage", "neither blurred nor faded"]),
       st.sampled_from(["", " visible", " is present", " anywhere", " on their faces", " in the sky"]), st.booleans(), st.booleans())
def test_a_sentence_with_a_negation_is_never_cut(defects, tail, bw, detail):
    for text in (f"Sharp focus on the couple, with {defects}{tail}.", f"{defects.capitalize()}{tail}."):
        assert cap._clean_text(text, bw, detail) == text


@pytest.mark.parametrize("text", [
    # replies of the local vision model (Qwen 3.5 9B) to the example photos
    "A plain, light-colored background that is out of focus, keeping the attention on the subject.",
    "A plain, light gray background that is softly out of focus behind the subject.",
    "Shallow depth of field, with the foreground girl in sharp focus and the background slightly blurred.",
    "The post is dark gray with visible wood grain and texture.",
    "Weathered wood grain.",
    "Rough, grainy wood surface",
    "A plain, light gray studio backdrop with a soft gradient fading to white at the edges.",
    "A person crouches on a train platform while another stands nearby under a bright, hazy sky.",
    "The post shows signs of wear and age.",
    "Natural, true-to-life colors with a soft, muted palette.",
    # details that share a word with print damage
    "A boy in faded, torn overalls and a dusty hat.",
    "The boy is slightly out of focus, wearing overalls and muddy boots.",
    "A dark, blurred background of trees.",
    "A plain, slightly blurred background.",
    "Warm, nostalgic mood.",
    "Rolling hills and hazy mountains.",
    "A church with stained glass and a stained oak door.",
    "A woman in tears holds a letter.",
    "Soft, fading light.",
    "Navy, burgundy, black and white.",
    "Black, white and natural skin tones.",
    "White background with soft focus.",
    "The background is black with heavy vignetting.",
    "A lovely faded letter on a table.",
    "Nothing is blurred, faded or torn.",
    "A man in a black and white striped tie, holding a black-and-white dog.",
    "The backdrop fades gently into white at the bottom.",
    "An old man sits by an old picture frame.",
    "A barefoot boy in overalls, faded and torn.",
    "A painted studio backdrop, faded and stained along the left edge.",
    "Soft shadows on the left, fading toward the right.",
    "An old portrait hangs above the fireplace.",
    "A black-and-white photograph stands on the piano.",
    "Four waiters pose in front of a cafe, all in black and white.",
    "A photograph not taken in black and white.",
    "Handwritten text reads \"Old photo, faded, 1932\" along the bottom edge.",
])
def test_scene_descriptions_stay_as_written(text):
    for bw in (False, True):
        for detail in (False, True):
            assert cap._clean_text(text, bw, detail) == text


@pytest.mark.parametrize("text, expected", [
    ("shallow, background blurred", "shallow."),
    ("Shallow depth of field, with the background softly blurred.", "Shallow depth of field."),
    ("Shallow, with the background slightly out of focus.", "Shallow."),
    ("A plain light gray backdrop, softly out of focus.", "A plain light gray backdrop."),
    ("Even studio light, with slight vignetting at the corners.", "Even studio light."),
    ("The background is blurred, with green trees and a wooden fence.", "Green trees and a wooden fence."),
    ("Calm, proud and formal, slightly nostalgic.", "Calm, proud and formal."),
    ("Slightly soft focus throughout, with visible film grain.", ""),
    ("The image is overexposed and has low contrast.", ""),
])
def test_clauses_about_the_camera_go(text, expected):
    for bw in (False, True):
        assert cap._clean_text(text, bw) == expected


def test_an_object_field_loses_only_clauses_about_the_camera():
    for text, expected in (("A young man standing behind the chair, slightly out of focus.", "A young man standing behind the chair."),
                           ("Fair skin, slightly blurred.", "Fair skin."), ("Slightly blurred.", ""),
                           ("Smooth silk. The image is overexposed.", "Smooth silk.")):
        for bw in (False, True):
            assert cap._clean_text(text, bw, detail=True) == expected


@pytest.mark.parametrize("text, expected", [
    ("A family on a porch. There are scratches and dust specks across the surface.", "A family on a porch."),
    ("A family portrait, the edges of the photograph faded.", "A family portrait."),
    ("The print is scratched, and two boys sit on a fence.", "Two boys sit on a fence."),
    ("The print is torn at the corners.", ""),
    ("A faded, scratched photograph of a family.", "A photograph of a family."),
    ("An old, badly creased family portrait.", "A family portrait."),
    ("A restored 1890s cabinet photograph of a man.", "An 1890s cabinet photograph of a man."),
    ("Sepia tones.", ""),
])
def test_print_damage_goes_from_the_fields_about_the_photo(text, expected):
    for bw in (False, True):
        assert cap._clean_text(text, bw) == expected


def test_an_object_keeps_its_place():
    for text in ("Blurred background", "Left foreground", "Sitting in the soft-focus background"):
        assert cap._clean_text(text, detail=True) == text
    assert cap._clean_text("Background, slightly blurred", detail=True) == "Background."


def test_opening_words_about_the_print_go_alone():
    assert cap._clean_text("A lovely, slightly faded photograph of a family.") == "A lovely, slightly faded photograph of a family."
    assert cap._clean_text("sepia portrait of a man") == "portrait of a man"
    assert cap._clean_text("A crowd of 1,000 people, slightly blurred.") == "A crowd of 1,000 people."


def test_wear_in_an_object_field_belongs_to_the_object():
    for text in ("Denim overalls, faded and torn.", "Leather boots, scratched.", "Creased.", "Fine grain.", "Sailor suit, black and white."):
        assert cap._clean_text(text, detail=True) == text
    assert cap._clean_text("A seated woman. The photo is scratched and stained.", detail=True) == "A seated woman."


@pytest.mark.parametrize("text, expected", [
    ("A black-and-white studio portrait of a sailor.", "A studio portrait of a sailor."),
    ("A faded, black-and-white outdoor photograph of two boys.", "An outdoor photograph of two boys."),
    ("Black-and-white photograph of a bride.", "Photograph of a bride."),
    ("A family photograph taken in black and white in the 1940s.", "A family photograph in the 1940s."),
    ("A family poses in a garden, in black and white.", "A family poses in a garden."),
    ("The image is in black and white.", ""),
    ("Black and white with a full tonal range.", ""),
    ("Black, white and shades of gray.", ""),
    ("Soft greens and browns, monochrome.", "Soft greens and browns."),
])
def test_only_a_black_and_white_result_may_say_so(text, expected):
    assert cap._clean_text(text) == expected
    kept = cap._clean_text(text, bw=True)
    assert kept == text.replace("faded, ", "")


@given(CAPTION, st.booleans(), st.none() | st.integers(0, 3), st.booleans())
def test_sanitize_keeps_the_schema(caption, portrait, max_people, bw):
    out = cap.sanitize(caption, portrait, max_people, bw)
    assert set(out) <= set(cap.KEYS) | {"style_medium", "artistic_style"}
    assert out["style_medium"] == "photograph" and out["artistic_style"] == "realistic"
    assert all(strings(out))
    for obj in out.get("objects", []):
        assert set(obj) <= set(cap.OBJECT_KEYS) and obj["description"]
    people = [o for o in out.get("objects", []) if any(k in o for k in ("pose", "expression", "clothing", "gender"))]
    if not portrait:
        assert not people
    elif max_people is not None:
        assert len(people) <= max_people


@given(CAPTION, st.booleans(), st.sampled_from([r"\bdog\w*", r"\b(?:coat|sky)\b", r"\bwom[ae]n\b"]))
def test_drop_mentions_leaves_no_mention(caption, portrait, pattern):
    out = cap.drop_mentions(cap.sanitize(caption, portrait), pattern)
    rx = re.compile(pattern, re.I)
    for key, v in out.items():
        if key not in ("style_medium", "artistic_style"):
            assert not any(rx.search(s) for s in strings(v))


def test_black_and_white_prompts_ask_for_tones_not_colors():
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
    for phrase in ("dark hair in soft finger waves", "a pool of warm light", "a stream of sunlight"):
        assert not re.search(pattern, phrase)
    for phrase in ("a calm lake", "the sea at dusk", "clear water"):
        assert re.search(pattern, phrase)


def test_color_names_are_not_a_sky_or_the_sea():
    from photo_finish import scene
    dress = {"objects": [{"description": "A girl in a sky blue dress.", "clothing": "A sky-blue cotton dress, a sea green sash and a snow white collar."}]}
    for pattern, _ in scene.VERIFY.values():
        pattern = scene.NOT_A_COLOR + pattern
        assert cap.drop_mentions(json.loads(json.dumps(dress)), pattern) == dress
    assert re.search(scene.NOT_A_COLOR + scene.VERIFY["sky"][0], "a girl in a sky blue dress under a blue sky")


def test_an_extended_photo_leaves_writing_out_of_the_caption():
    for prompt in (cap.PORTRAIT, cap.SCENE, cap.PORTRAIT_BW, cap.SCENE_BW):
        out, changed = cap.without_writing(prompt)
        assert changed and cap.NO_WRITING in out
        assert not any(rule in out for rule in cap.WRITING_RULES)
        assert out.replace(cap.NO_WRITING, "") == prompt.replace(next(r for r in cap.WRITING_RULES if r in prompt), "")
    edited = "Describe the photo. Mention any writing on it."
    assert cap.without_writing(edited) == (edited, False)


@pytest.mark.parametrize("description", [
    # props in real replies that were counted as people and left out
    "A wooden post supports the woman's feet.",
    "A dark wooden chair is partially visible behind the seated woman.",
    "A simple, dark gray curtain or backdrop behind the women, providing a neutral background for the portrait.",
    "A small oval portrait of a woman.", "A man's bicycle.", "A horse-drawn cart.", "Boys' caps on a shelf.",
    "Behind the couple, a painted balustrade.",
])
def test_a_thing_described_by_a_person_is_not_a_person(description):
    prop = {"description": description, "texture": "Smooth.", "pose": "N/A", "clothing": "None"}
    kept = {"description": description, "texture": "Smooth."}
    woman = {"description": "A young woman.", "pose": "Seated."}
    omitted, dropped = [], []
    out = cap.sanitize({"objects": [prop, woman]}, True, max_people=1, omitted=omitted, dropped=dropped)
    assert out["objects"] == [kept, woman]
    assert cap.sanitize({"objects": [prop]}, False, omitted=omitted, dropped=dropped)["objects"] == [kept]
    assert not omitted and not dropped


@pytest.mark.parametrize("description", [
    "A young girl with blonde hair.", "Two women seated.", "A group of children on a lawn.", "In the background, a man leans on a fence.",
    "There is a boy by the gate.", "One of the women.", "Another child stands behind the chair.", "A small dog.", "He stands at the back.",
])
def test_people_stay_out_of_a_scene_caption(description):
    assert "objects" not in cap.sanitize({"objects": [{"description": description}]}, False)


def test_a_removed_description_keeps_its_person():
    person = {"description": "Slightly blurred.", "pose": "Seated.", "clothing": "A red coat."}
    assert cap.sanitize({"objects": [person]}, True)["objects"] == [dict(person, description="A person")]
    person["description"] = "A woman in front of a blue sky."
    verified = cap.drop_mentions({"objects": [person, {"description": "A man in front of a blue sky."}]}, r"\bsky\b")
    assert verified["objects"] == [dict(person, description="Woman")]


def test_inscriptions_are_literal_during_verification():
    text = "A sign marked \u201cBlue Sky Photography\u201d. A blue sky."
    assert cap.drop_mentions({"short_description": text}, r"\bsky\b")["short_description"] == "A sign marked \u201cBlue Sky Photography\u201d."


def test_the_report_lists_what_the_cleanup_did():
    data = {"short_description": "A woman and a dog.",
            "background_setting": "A painted backdrop. Visible creases across the image.",
            "lighting": "Soft window light.",
            "aesthetics": {"composition": "Centered.", "mood_atmosphere": "Nostalgic."},
            "objects": [{"description": "A woman.", "clothing": ["navy coat", "white blouse"], "pose": " "},
                        {"description": "A man.", "pose": "Standing."},
                        {"description": "Slightly blurred.", "texture": "Canvas."}, {}, "a fence"]}
    dropped, changed, omitted = [], [], []
    out = cap.sanitize(data, True, max_people=1, dropped=dropped, changed=changed, omitted=omitted)
    assert out["objects"] == [{"description": "A woman."}]
    assert changed == ["background_setting"]
    assert omitted == ["object 2 (person limit)"]
    # a field in the wrong shape can't be used, so the report names it too
    assert dropped == ["object 1.clothing", "object 3.description", "object 3", "object 5", "lighting", "aesthetics.mood_atmosphere"]
