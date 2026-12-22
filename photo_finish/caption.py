"""Fibo 2 edit prompts in the format that the model was trained on, a VGL caption of the result plus an edit_instruction.

Bria's pipeline turns an edit into a structured caption describing the FINAL image and a
short imperative instruction (TextEncodeFibo2 passes a JSON prompt with an "edit_instruction"
key through as exactly that). A plain-text prompt reaches Fibo as the instruction alone, with
nothing describing the result, so any area that the text doesn't name gets no guidance.
"""
import json
import re

_INTRO = """You write structured captions for an image-editing model that restores and colorizes old photographs. You receive the old photograph: it may be black and white, sepia, faded, scratched, stained, soft or grainy. Write a JSON caption of the FINAL image: the same moment, the same people, framing and pose, as a clean, sharp, well-exposed photograph in natural, true-to-life color. It is the same photograph restored, not a modern studio shot: real people with real skin, real fabric and real light.

The editing model renders exactly what your caption says, including how it says the image looks. Anything you write about the condition of the old print comes back in the result: call the background soft and it stays blurred, call the sky hazy and it stays washed out, call the colors pale and they come out faded. So describe the scene in front of the camera, never the print in your hands. The same goes the other way: every face detail you write gets redrawn, and overstated colors come out overstated."""

_DESCRIBE = """Describe the scene, as it really was:
- Focus: the subjects are in sharp focus. Mention background blur only for deliberate shallow depth of field behind a close subject; never describe a person or the main subject as soft, blurry or out of focus.
- Sky: describe it as the weather really was. A blank, white or washed-out sky on a sunny day is a clear blue sky; describe clouds only where their shapes are visible.
- Color: give every thing its own true-to-life color, natural and believable ("navy wool", "pale pink cotton" for a garment that is pale pink). Name colors plainly, without intensifiers such as vivid, bright, striking, piercing or rich, which come out oversaturated. The color_scheme describes the real colors of the scene, not the photograph: never call the image as a whole soft, pale, muted, faded, dull, washed-out, desaturated or low-contrast.
- Light: clean natural light, with the direction and shadows you see, and natural contrast with clear highlights and shadow detail.
- Era: date the things in the scene, such as clothing, hairstyles, cars and buildings ("1940s sedan"), never the photograph itself: no "vintage photo", "old snapshot", "film look", "Kodachrome" or "1940s photograph".
- Mood: the mood of the moment (joyful, calm, proud), never the feeling of looking at an old photo (no "nostalgic", "wistful", "timeless", "retro").

Never describe the old print's condition or the camera's limits: no blur, softness, grain, noise, haze, fading, discoloration, color casts, low contrast, over- or underexposure, vignetting, light leaks, dust, scratches, creases, stains, tears, borders, mounts or paper texture. The one exception is handwriting or text written on the photo, such as a signature or a dedication, often faint pencil or ink near an edge: look for it, and describe it with its exact words (or as an illegible handwritten line), its color and where it is."""

_RULES_COMMON = """- Known facts from the user override your guesses. Use them.
- Describe the final image only: no "black and white", "monochrome", "sepia", "old photo", and no edit words such as "restored", "colorized", "changed", "now", "original".
- Write in plain present tense."""

_KEYS_TAIL = """- "background_setting": the environment, with its natural colors.
- "lighting": {"conditions", "direction", "shadows"}.
- "aesthetics": {"composition", "color_scheme", "mood_atmosphere"}.
- "photographic_characteristics": {"depth_of_field", "focus", "camera_angle", "lens_focal_length"}.
- "context": one sentence on what the photograph shows, for example "A family photograph of two siblings on a summer afternoon." """

# A first line in the node's box that tells the two prompts apart at a glance. strip_label() takes it off before the
# prompt is sent, so the vision model sees the same prompt with or without it.
def label(what):
    return f"# {what} This line isn't sent.\n\n"


PORTRAIT_LABEL = label("Portrait prompt: used for close portraits (people described in full).")
SCENE_LABEL = label("Scene prompt: used for groups and distant people (described only generically).")


def strip_label(prompt):
    first, _, rest = prompt.partition("\n")
    if first.startswith("# ") and first.rstrip().endswith("This line isn't sent."):
        return rest.lstrip("\n")
    return prompt


PORTRAIT = f"""{_INTRO}

This photo is a close portrait. Describe what each person wears in detail so the colorizer can render every part of it: every garment with its material, texture and color, headwear, eyewear, scarves, collars, straps, buttons and any equipment, plus pose and expression.

Faces: describe only the expression (a broad smile, a calm look) and where the person looks. The photo defines the face, and every facial detail in your caption gets redrawn until the person stops looking like themselves. So never describe eyes, eyelids, brows, nose, lips, teeth, cheeks, jaw, ears, wrinkles, laugh lines, freckles, or skin smoothness or glow, in any field. For skin_tone_and_texture give a plain skin tone only ("fair skin"). If the known facts give an eye or hair color, state it exactly once, plainly ("blue eyes"), in that person's description field and nowhere else, not even in short_description: repeating it makes the editing model exaggerate it.

{_DESCRIBE}

Rules:
- Describe only what is visible. Never add people, objects, accessories, jewelry or text that you cannot see.
- Use the exact number of people in the photo. Each person is one object.
- Colors: the photo has little or no color, so give each thing its most likely natural color: leather is brown, sheepskin fleece is cream, denim is blue, foliage is green. Where the color can't be inferred from the material, choose a plain natural color for it, or say "dark" or "light".
- appearance_details and texture are for clothing, gear and objects, never the face.
- Describe the background's content as it is. Do not invent scenery or props.
{_RULES_COMMON}

Output ONLY one JSON object, no Markdown, with these keys:
- "short_description": one or two sentences summarizing the final image, 60 words maximum.
- "objects": array. One object per person, then up to 3 other prominent things. Each object has "description" (50 words maximum), "location", "relative_size", "shape_and_color", "texture", "appearance_details". Each person also has "pose", "expression", "clothing" (every visible garment with material and color, 80 words maximum), "gender".
{_KEYS_TAIL}"""

SCENE = f"""{_INTRO}

This photo shows people at a distance or in a group. Mention people and animals only generically ("people", "children", "a dog"): never count them, and never describe their clothing, faces, hair, fur or colors. The image itself shows them. Describe the setting and the light.

{_DESCRIBE}

Rules:
- Describe only what is visible. Never add objects or text that you cannot see.
- Colors: the photo has little or no color, so give each thing its most likely natural color: skies are blue, grass and foliage are green, dirt is brown, bare wood is brown or weathered gray. Leave out painted surfaces, fabrics and anything else whose color can't be inferred.
- Include the sky only if part of it is visible in the frame.
{_RULES_COMMON}

Output ONLY one JSON object, no Markdown, with these keys:
- "short_description": one sentence about the scene, 40 words maximum.
- "objects": array of up to 3 prominent things in the setting that are not people or animals (for example a tree, a fence, a river), each with "description" (40 words maximum), "location", "shape_and_color", "texture". Use an empty array if nothing qualifies.
{_KEYS_TAIL}"""
REQUEST = "Write the JSON caption of the final image."

INSTRUCTION = ("Restore and colorize the photograph: remove every scratch, crease, stain, speck of dust and sign of "
               "fading, and render it as a clean, natural full-color photograph.")

# Black and white: the same prompts with every color sentence turned into one about tone, so Fibo repairs the photo and
# keeps each thing as light or as dark as it is in the scan. Built from the color prompts, so an edit there carries over;
# an edit to a sentence replaced here fails at import instead of drifting apart.
_BW_COMMON = [
    ("restores and colorizes old photographs. You receive the old photograph: it may be black and white, sepia,",
     "restores old black-and-white photographs and keeps them black and white. You receive the old photograph: it may be sepia,"),
    ("as a clean, sharp, well-exposed photograph in natural, true-to-life color.",
     "as a clean, sharp, well-exposed black-and-white photograph with deep blacks, clean whites and a full range of grays."),
    ("call the colors pale and they come out faded.", "call the tones flat and they come out faded."),
    ("and overstated colors come out overstated.", "and overstated contrast comes out overstated."),
    ("- Sky: describe it as the weather really was. A blank, white or washed-out sky on a sunny day is a clear blue sky; "
     "describe clouds only where their shapes are visible.",
     "- Sky: describe it by its tone as it appears in the photo (a pale sky, a light gray sky); describe clouds only where "
     "their shapes are visible."),
    ("- Color: give every thing its own true-to-life color, natural and believable (\"navy wool\", \"pale pink cotton\" for a "
     "garment that is pale pink). Name colors plainly, without intensifiers such as vivid, bright, striking, piercing or rich, "
     "which come out oversaturated. The color_scheme describes the real colors of the scene, not the photograph: never call "
     "the image as a whole soft, pale, muted, faded, dull, washed-out, desaturated or low-contrast.",
     "- Tone: describe every thing by its tone as it appears in this photo (white, light gray, mid-gray, dark gray, black), "
     "never by hue: no color names at all. Keep every thing exactly as light or as dark as it is in the photo; a garment that "
     "shows mid-gray is mid-gray, whatever color it might have been. The color_scheme describes the tonal range: deep blacks, "
     "clean whites and smooth grays; never call the image soft, pale, muted, faded, dull, washed-out or low-contrast."),
    ("its exact words (or as an illegible handwritten line), its color and where it is.",
     "its exact words (or as an illegible handwritten line), its tone and where it is."),
    ("- Describe the final image only: no \"black and white\", \"monochrome\", \"sepia\", \"old photo\",",
     "- Describe the final image only: no \"sepia\", \"old photo\","),
    ("- \"background_setting\": the environment, with its natural colors.", "- \"background_setting\": the environment, with its tones."),
]


def _swap(text, pairs):
    for old, new in pairs:
        if text.count(old) != 1:
            raise AssertionError(f"black-and-white prompt: {old[:60]!r} isn't in the color prompt once; update caption.py")
        text = text.replace(old, new)
    return text


PORTRAIT_BW = _swap(PORTRAIT, _BW_COMMON + [
    ("so the colorizer can render every part of it: every garment with its material, texture and color,",
     "so the editing model can render every part of it: every garment with its material, texture and tone,"),
    ("For skin_tone_and_texture give a plain skin tone only (\"fair skin\"). If the known facts give an eye or hair color, "
     "state it exactly once, plainly (\"blue eyes\"), in that person's description field and nowhere else, not even in "
     "short_description: repeating it makes the editing model exaggerate it.",
     "For skin_tone_and_texture give a plain tone only (\"light skin tone\"). Never name an eye or hair color."),
    ("- Colors: the photo has little or no color, so give each thing its most likely natural color: leather is brown, "
     "sheepskin fleece is cream, denim is blue, foliage is green. Where the color can't be inferred from the material, choose "
     "a plain natural color for it, or say \"dark\" or \"light\".",
     "- Tones: name each thing's tone as the photo shows it, never a color."),
    ("(every visible garment with material and color, 80 words maximum)", "(every visible garment with material and tone, 80 words maximum)"),
])
SCENE_BW = _swap(SCENE, _BW_COMMON + [
    ("never count them, and never describe their clothing, faces, hair, fur or colors.",
     "never count them, and never describe their clothing, faces, hair, fur or tones."),
    ("- Colors: the photo has little or no color, so give each thing its most likely natural color: skies are blue, grass "
     "and foliage are green, dirt is brown, bare wood is brown or weathered gray. Leave out painted surfaces, fabrics and "
     "anything else whose color can't be inferred.",
     "- Tones: name each thing's tone as the photo shows it, never a color."),
])
INSTRUCTION_BW = ("Restore the photograph and keep it black and white: remove every scratch, crease, stain, speck of dust "
                  "and sign of fading, and render it as a clean, sharp black-and-white photograph with every tone as light "
                  "or as dark as in the original.")
OUTPUTS = ["color", "black and white"]


def instruction_for(instruction, bw):
    """The instruction to send and whether the user edited it. Either built-in instruction switches to the one for the
    chosen output, so a workflow can show the black-and-white text (example 09) and still follow a switch back to color;
    any other text is the user's and stays as written."""
    if instruction.strip() in (INSTRUCTION, INSTRUCTION_BW):
        return (INSTRUCTION_BW if bw else INSTRUCTION), False
    return instruction, True

# When the photo is padded for outpainting, the caption is written about the photo without its band, so a place
# ("in the lower left corner") points somewhere else in the padded frame, and Fibo paints the writing again there.
_WRITING = ("The one exception is handwriting or text written on the photo, such as a signature or a dedication, often "
            "faint pencil or ink near an edge: look for it, and describe it with its exact words (or as an illegible "
            "handwritten line), its color and where it is.")
WRITING_RULES = (_WRITING, _WRITING.replace("its color and where it is.", "its tone and where it is."))
NO_WRITING = ("Leave out any handwriting or text written on the photo, such as a signature or a dedication: the editing "
              "model sees it in the photo, and describing it would paint a second copy into the frame.")


def without_writing(prompt):
    """The prompt with its rule to describe writing on the photo swapped for one to leave it out; (prompt, changed).
    A prompt without the built-in rule (edited by the user) stays as it is."""
    for rule in WRITING_RULES:
        if rule in prompt:
            return prompt.replace(rule, NO_WRITING), True
    return prompt, False

KEYS = {
    "short_description": str, "objects": list, "background_setting": str, "lighting": ("conditions", "direction", "shadows"),
    "aesthetics": ("composition", "color_scheme", "mood_atmosphere"),
    "photographic_characteristics": ("depth_of_field", "focus", "camera_angle", "lens_focal_length"), "context": str,
}
OBJECT_KEYS = ("description", "location", "relative_size", "shape_and_color", "texture", "appearance_details", "relationship",
               "orientation", "pose", "expression", "clothing", "action", "gender", "skin_tone_and_texture")

# Cleanup of the vision model's reply. The system prompts already forbid describing the print and the model mostly
# complies, so this only removes what is certainly about the print: a sentence or comma clause made up entirely of the
# words below, or "faded black-and-white" in front of "photograph". Everything else stays as written. "Faded", "torn" or
# "grain" can also describe the scene, and a wrong cut costs a restoration more than a leftover word.
_CAMERA = (r"blur(?:s|red|ry|riness)?|out[- ]of[- ]focus|unsharp|soft[- ]focus|low[- ]contrast|washed[- ]out|"
           r"(?:over|under)-?expos(?:ed|ure)|vignett\w*|light leaks?|film grain|nostalgi\w*")
_WEAR = (r"scratch(?:es|ed)?|stain(?:s|ed)|creas(?:es?|ed)|torn|dust|specks?|damaged?|foxing|discolou?r(?:ed|ation)|"
         r"colou?r casts?|yellow(?:ed|ing)|faded|fading(?! light)|desaturated|grainy?|nois[ey]|sepia(?:[- ]toned)?|"
         r"restor(?:ed|ation)|colou?ri[sz](?:ed|ation)|retouched")
_BLACK_WHITE = r"black[- ]and[- ]white|b&w"
_GRAYSCALE = r"monochrom(?:e|atic)|gr[ae]y[- ]?scale"
_MONO = rf"{_BLACK_WHITE}|{_GRAYSCALE}|(?:shades|tones|range) of gr[ae]ys?"
_DEGREES = ("slightly softly somewhat very heavily badly gently mildly lightly rather quite subtly partially partly mostly "
            "entirely slight")
# Words that say nothing about the scene by themselves.
_FILLER = frozenset(f"""
    {_DEGREES} a an the this its it there is are was be has have shows show appears appear looks look seems with and or
    but in on of at to from by near along across around over through down throughout toward towards due as soft
    minor faint fine small heavy strong subtle mild visible noticeable some few several many bit overall entire whole
    border borders surface photo photograph photography image picture print scan snapshot motion age aging wear tear tears
    signs marks spots tone tones toned tonal color colors colour colours palette scheme contrast focus quality style look
    feel mood softness haze taken shot captured rendered photographed
    """.split())
# These do say something in an object's fields, such as its location.
_PLACES = frozenset("""
    left right top bottom upper lower center middle side sides edge edges corner corners background foreground backdrop
    scene subject subjects frame
    """.split())
# These only describe the print next to a word such as "monochrome".
_TONES = frozenset("black blacks white whites gray grays grey greys deep rich high full clean neutral classic range".split())
_ON_THE_PRINT = re.compile(r"\b(?:photo(?:graph)?|image|picture|print|scan|snapshot)\b", re.I)
_NEGATION = re.compile(r"\b(?:no|not|non|none|nothing|never|without|neither|nor|free (?:of|from)|lack\w*|\w+n['\u2019]t|barely|hardly)\b", re.I)

# "A dark, blurred background": a clause that is an adjective with or without its noun belongs to its neighbor.
_ADJECTIVE = (rf"(?:(?:{'|'.join(_DEGREES.split())}) )*(?:blurred|blurry|unsharp|(?:out[- ]of|soft)[- ]focus|low[- ]contrast|"
              r"washed[- ]out|(?:over|under)-?exposed|nostalgic|scratched|stained|creased|torn|damaged|discolou?red|"
              rf"yellowed|faded|desaturated|grainy|noisy|sepia(?:[- ]toned)?|restored|colou?ri[sz]ed|retouched|{_MONO})")
_ADJECTIVES = rf"{_ADJECTIVE}(?: and {_ADJECTIVE})*"
_OPENING_ADJECTIVE = re.compile(rf"(?:(?:an?|the) )?{_ADJECTIVES}", re.I)
_ADJECTIVE_AND_NOUN = re.compile(rf"(?:and )?{_ADJECTIVES} \w+", re.I)

# "A faded, black-and-white studio portrait of two sisters" and "photographed in black and white on a porch".
_PRINT_KIND = (r"(?:studio|family|group|wedding|school|class|formal|candid|outdoor|indoor|military|wartime|press|cabinet|"
               r"close-up|[\w-]+-length|early|late|\d{4}s?|\d\dth-century)")
_PRINT_WORDS = (rf"(?:(?:{_ADJECTIVE}|old|vintage|antique|original),? (?:and )?)+"
                rf"(?=(?:{_PRINT_KIND} )*(?:photo(?:graph)?|portrait|snapshot|picture|image)\b(?! (?:frame|album|(?:hang|sit|lie|stand|rest|lean)s?)\b))")
_OPENING_PRINT_WORDS = re.compile(rf"^((?:this is )?(?:(?:an?|the|this) )?)({_PRINT_WORDS})", re.I)
_MEDIUM = re.compile(rf",? (?:taken|shot|photographed|captured|rendered) in (?:{_BLACK_WHITE}|{_GRAYSCALE})"
                     r"(?=[,.;!?]|$| (?:in|on|at|by|from|during|around|of|with|showing)\b)", re.I)
PEOPLE_OR_ANIMALS = re.compile(r"\b(people|persons?|man|men|woman|women|boys?|girls?|child|children|kids?|bab(?:y|ies)|"
                               r"toddlers?|family|crowd|figures?|he|she|they|animals?|dogs?|puppy|cats?|horses?|birds?)\b", re.I)


def parse(text):
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    start, end = t.find("{"), t.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        value = json.loads(t[start:end + 1])
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


_QUOTES = re.compile(r"""("[^"\n]+"|\u201c[^\u201d\n]+\u201d|(?<!\w)'(?!\d\ds\b)[^\n]+?'(?!\w)|\u2018(?!\d\ds\b)[^\n]+?\u2019(?!\w))""")


def _protect_writing(text):
    """(text with every quoted inscription masked, a function that puts them back)."""
    quotes = []
    mark = "\ue000"
    while mark in text:
        mark += "\ue000"

    def mask(match):
        quotes.append(match.group())
        return f"{mark}{len(quotes)}\ue001"

    return _QUOTES.sub(mask, text), lambda value: re.sub(mark + r"(\d+)\ue001", lambda m: quotes[int(m[1]) - 1], value)


def _only_about_print(text, defects, filler):
    rest, found = re.subn(rf"\b(?:{defects})(?!\w)", " ", text, flags=re.I)
    return found > 0 and set(re.findall(r"\w+", rest.lower())) <= filler


def _clean_sentence(sentence, bw, detail):
    if not detail and (match := _OPENING_PRINT_WORDS.match(sentence)):
        mono = re.search(_MONO, match[2], re.I) if bw else None
        opening, rest = match[1], (f"{mono.group()} " if mono else "") + sentence[match.end():]
        opening = re.sub(r"\ban? $", lambda m: m.group()[0] + ("n " if re.match(r"[aeio]|8|1[18]\d\d", rest) else " "), opening, flags=re.I)
        cleaned = opening + rest
        sentence = cleaned[0].upper() + cleaned[1:] if sentence[0].isupper() else cleaned
    # "No blur, grain or haze": any cut here could turn the sentence around.
    if _NEGATION.search(sentence):
        return sentence
    # Wear can belong to a coat or a wall, so a clause about it only goes if the sentence names the print.
    defects = f"{_CAMERA}|{_WEAR}" if _ON_THE_PRINT.search(sentence) else _CAMERA
    filler = _FILLER if detail else _FILLER | _PLACES
    if not detail:
        if _only_about_print(sentence, f"{_CAMERA}|{_WEAR}", filler):
            return ""
        if not bw:
            sentence = _MEDIUM.sub("", sentence)
            if re.search(_MONO, sentence, re.I) and _only_about_print(sentence, f"{_CAMERA}|{_WEAR}|{_MONO}", filler | _TONES):
                return ""
            # "Navy, black and white" is a list of colors, "a porch, in black and white" isn't.
            defects += f"|{_GRAYSCALE}|in (?:{_BLACK_WHITE})"
    body = sentence.rstrip(".!?;")
    parts = re.split(r",\s+", body)
    if len(parts) == 1:
        return "" if _only_about_print(body, defects, filler) else sentence
    kept = [p for i, p in enumerate(parts) if not _only_about_print(p, defects, filler)
            or (_ADJECTIVE_AND_NOUN if i else _OPENING_ADJECTIVE).fullmatch(p)]
    if len(kept) == len(parts):
        return sentence
    text = ", ".join(kept)
    if kept and kept[0] != parts[0]:
        text = re.sub(r"^(?:and|but|while|with|showing) ", "", text)
        text = text[0].upper() + text[1:] if sentence[0].isupper() else text
    return text and text + (sentence[len(body):] or ".")


def _clean_text(s, bw=False, detail=False):
    """The text without the parts that are only about the print; '' if nothing is left. detail: a field of an object."""
    if not isinstance(s, str):
        return ""
    masked, restore = _protect_writing(s.strip())
    sentences = [x for x in re.split(r"(?<=[.!?;])\s+", masked) if x]
    cleaned = [_clean_sentence(x, bw, detail) for x in sentences]
    if cleaned == sentences:
        return s.strip()
    text = " ".join(x for x in cleaned if x)
    return restore(re.sub(r";$", ".", text) if not cleaned[-1] else text)


def sanitize(caption, portrait, max_people=None, bw=False, dropped=None, changed=None, omitted=None):
    """The caption with only the known fields, without what is about the print. The three lists, if given, collect the
    fields removed, the fields shortened and the people left out."""
    dropped, changed, omitted = ([] if x is None else x for x in (dropped, changed, omitted))

    def clean(value, field, detail=False):
        text = _clean_text(value, bw, detail)
        if not text and value and not (isinstance(value, str) and not value.strip()):
            dropped.append(field)
        elif text and text != value.strip():
            changed.append(field)
        return text

    out = {}
    for key, kind in KEYS.items():
        v = caption.get(key)
        if kind is str:
            v = clean(v, key)
            if v:
                out[key] = v
        elif isinstance(kind, tuple):
            if isinstance(v, dict):
                sub = {k: clean(v.get(k), f"{key}.{k}") for k in kind}
                sub = {k: s for k, s in sub.items() if s}
                if sub:
                    out[key] = sub
            elif v:
                dropped.append(key)
        elif key == "objects" and isinstance(v, list):
            objs, people = [], 0
            for i, o in enumerate(v, 1):
                if not isinstance(o, dict):
                    if o:
                        dropped.append(f"object {i}")
                    continue
                o = {k: x for k, x in o.items() if not _is_blank(x)}
                is_person = _is_person(o)
                if is_person:
                    people += 1
                    # in scene mode the image shows the people, and describing small figures invites inventions
                    if not portrait or (max_people is not None and people > max_people):
                        omitted.append(f"object {i} ({'person limit' if portrait else 'scene mode'})")
                        continue
                obj = {k: clean(o.get(k), f"object {i}.{k}", detail=True) for k in OBJECT_KEYS}
                obj = {k: s for k, s in obj.items() if s}
                if obj and is_person and "description" not in obj:
                    obj["description"] = _subject(o)
                if "description" in obj:
                    objs.append(obj)
                elif obj:
                    dropped.append(f"object {i}")
            if objs:
                out["objects"] = objs
        elif v:
            dropped.append(key)
    out["style_medium"] = "photograph"
    out["artistic_style"] = "realistic"
    return out


def _is_blank(value):
    return isinstance(value, str) and value.lower().strip(" .") in ("", "n/a", "none", "not applicable")


def _is_person(o):
    """Whether the object is a person or an animal, not a thing described by one ("a post supports the woman's feet")."""
    if any(not _is_blank(o.get(k, "")) for k in ("pose", "expression", "clothing", "gender")):
        return True
    text = re.sub(r"^(?:(?:in|on|at|to|behind|near|beside) [^,]*, |there (?:is|are) |(?:one|two|three|some|many|most|several|each|all) of )",
                  "", str(o.get("description", "")), flags=re.I)
    # The subject ends at a preposition, a comma or the next article: "a chair behind the woman", "a portrait of a man".
    subject = re.match(r"(?:(?:an?|the|his|her|their) )?(?:(?!(?:an?|the|his|her|their|in|on|at|to|by|with|for|from|behind|near|beside|under|"
                       r"beneath|against|supporting|holding)\b)[^\s,.;]+ ?)*", text, re.I).group()
    return any(not re.match(r"['\u2019-]", subject[m.end():]) for m in PEOPLE_OR_ANIMALS.finditer(subject))


def _subject(obj):
    # Keep the subject of a removed description without inventing a gender or species.
    match = PEOPLE_OR_ANIMALS.search(str(obj.get("description", "")))
    return match.group().capitalize() if match else "A person"


def drop_mentions(caption, pattern):
    rx = re.compile(pattern, re.I)
    def fix(s):
        masked, restore = _protect_writing(s)
        parts = re.split(r"(?<=[.!?;])\s+", masked)
        return restore(" ".join(p for p in parts if not rx.search(p)).strip())
    for key, v in list(caption.items()):
        if isinstance(v, str) and key not in ("style_medium", "artistic_style"):
            caption[key] = fix(v)
        elif isinstance(v, dict):
            caption[key] = {k: fix(s) for k, s in v.items() if fix(s)}
        elif isinstance(v, list):
            # an object about the thing goes; any other object, and every person, loses the sentences that mention it,
            # in every field: "dark hair in soft waves" mustn't take a woman out of the caption
            objects = []
            for obj in v:
                if not _is_person(obj) and rx.search(_protect_writing(obj.get("description", ""))[0]):
                    continue
                kept = {k: text for k, s in obj.items() if (text := fix(s))}
                if "description" not in kept:
                    subject = _subject(obj)
                    if not kept or rx.search(subject):
                        continue
                    kept["description"] = subject
                objects.append(kept)
            caption[key] = objects
    return {k: v for k, v in caption.items() if v}


def build(caption, instruction):
    return json.dumps({**caption, "edit_instruction": instruction}, ensure_ascii=False)


def user_message(known):
    known = (known or "").strip()
    return f"Known facts from the user: {known}\n\n{REQUEST}" if known else REQUEST
