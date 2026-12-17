"""Fibo 2 edit prompts in the format that the model was trained on, a VGL caption of the result plus an edit_instruction.

Bria's pipeline turns an edit into a structured caption describing the FINAL image and a
short imperative instruction (TextEncodeFibo2 passes a JSON prompt with an "edit_instruction"
key through as exactly that). A plain-text prompt reaches Fibo as the instruction alone, with
nothing describing the result, so any area that the text doesn't name gets no guidance.

A vision model writes the caption. For close portraits it describes the person's clothing
and gear in detail; for groups and distant people it leaves people undescribed (they're
only mentioned generically), since detailed descriptions of small figures invite invented
people. A deterministic cleanup enforces the schema and drops damage words and edit verbs.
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

# sentences describing damage or the edit itself don't belong in a caption of the result. A black-and-white result may
# say it's black and white.
_DAMAGE_OR_EDIT = (r"blurr\w*|out[- ]of[- ]focus|unsharp|soft[- ]focus|low[- ]contrast|washed[- ]out|"
                   r"over-?exposed|under-?exposed|vignett\w*|light leaks?|nostalgi\w*|"
                   r"sepia|desaturated|faded|fading|scratch\w*|"
                   r"stain\w*|damage\w*|torn|tears?|creases?|creased|dust|specks?|grain(?:y)?|noise|old photo\w*|"
                   r"restor\w*|coloriz\w*|colouris\w*|retouch\w*|edited|changed|original(?:ly)?")
_MONOCHROME = r"black[- ]and[- ]white|monochrom\w*|gr[ae]yscale"
DAMAGE_OR_EDIT = re.compile(rf"\b({_MONOCHROME}|{_DAMAGE_OR_EDIT})\b", re.I)
DAMAGE_OR_EDIT_BW = re.compile(rf"\b({_DAMAGE_OR_EDIT})\b", re.I)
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


def _clean_text(s, bw=False):
    """Remove the parts of a text about damage, print defects or the edit; returns '' if nothing is left.

    Only the offending clause goes, not its whole sentence: a field is often a single sentence, and
    dropping it would leave Fibo with nothing there at all (no background description, say), which
    it fills by inventing one."""
    if not isinstance(s, str):
        return ""
    kept = []
    for sentence in re.split(r"(?<=[.!?;])\s+", s.strip()):
        if not sentence:
            continue
        sentence = _strip_quality_words(sentence)
        if sentence and not (DAMAGE_OR_EDIT_BW if bw else DAMAGE_OR_EDIT).search(sentence):   # damage and edit talk still drops it
            kept.append(sentence)
    return " ".join(kept).strip()


# print-quality words go with any softening word before them ("softly out of focus"), and the rest of the
# sentence stays
QUALITY = re.compile(r"(?:\b(?:slightly|softly|somewhat|a bit|very|heavily|gently|mildly|lightly|rather|quite|subtly)\s+)?"
                     r"\b(?:blurr\w*|out[- ]of[- ]focus|unsharp|soft[- ]focus|low[- ]contrast|washed[- ]out|"
                     r"over-?exposed|under-?exposed|vignett\w*|light leaks?|nostalgi\w*|faded|fading|grainy|grain|"
                     r"desaturated)\b", re.I)
DANGLING = re.compile(r"\b(?:is|are|was|were|of|the|a|an|to|by|in|on|at|from)$", re.I)


def _strip_quality_words(sentence):
    """'A plain light gray backdrop, softly out of focus.' -> 'A plain light gray backdrop.';
    '' when only a fragment is left ('The sky is overexposed.').

    A later clause (after a comma) with a print-quality word goes whole: taking out only the word leaves a fragment
    ('..., with the background softly blurred' -> '..., with the background'). The first clause loses just the word,
    so 'A grainy photograph of two women' keeps the rest."""
    if not QUALITY.search(sentence):
        return sentence
    end = sentence[-1] if sentence[-1] in ".!?;" else "."
    first, *rest = re.split(r",\s*", sentence.rstrip(".!?;"))
    t = ", ".join([QUALITY.sub("", first)] + [c for c in rest if not QUALITY.search(c)])
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"\s+([,;])", r"\1", t)
    t = re.sub(r"([,;])(\s*[,;])+", r"\1", t).strip(" ,;")
    while True:                                    # 'Joyful and' -> 'Joyful'
        u = re.sub(r"(?:,|\s+(?:and|or|but|with|while))\s*$", "", t, flags=re.I).strip(" ,;")
        if u == t:
            break
        t = u
    if len(t.split()) < 1 or DANGLING.search(t):
        return ""
    return t + end


def sanitize(caption, portrait, max_people=None, bw=False):
    clean = lambda v: _clean_text(v, bw)
    out = {}
    for key, kind in KEYS.items():
        v = caption.get(key)
        if kind is str:
            v = clean(v)
            if v:
                out[key] = v
        elif isinstance(kind, tuple):
            if isinstance(v, dict):
                sub = {k: clean(v.get(k)) for k in kind}
                sub = {k: s for k, s in sub.items() if s}
                if sub:
                    out[key] = sub
        elif key == "objects" and isinstance(v, list):
            objs, people = [], 0
            for o in v:
                if not isinstance(o, dict):
                    continue
                is_person = _is_person(o)
                if is_person and not portrait:
                    continue  # in scene mode the image shows the people, and describing small figures invites inventions
                if is_person:
                    people += 1
                    if max_people is not None and people > max_people:
                        continue
                obj = {k: clean(o.get(k)) for k in OBJECT_KEYS}
                obj = {k: s for k, s in obj.items() if s}
                if obj.get("description"):
                    objs.append(obj)
            if objs:
                out["objects"] = objs
    out["style_medium"] = "photograph"
    out["artistic_style"] = "realistic"
    return out


def _is_person(o):
    return any(k in o for k in ("pose", "expression", "clothing", "gender")) or bool(PEOPLE_OR_ANIMALS.search(str(o.get("description", ""))))


def drop_mentions(caption, pattern):
    rx = re.compile(pattern, re.I)
    def fix(s):
        parts = re.split(r"(?<=[.!?;])\s+", s)
        return " ".join(p for p in parts if not rx.search(p)).strip()
    for key, v in list(caption.items()):
        if isinstance(v, str) and key not in ("style_medium", "artistic_style"):
            caption[key] = fix(v)
        elif isinstance(v, dict):
            caption[key] = {k: fix(s) for k, s in v.items() if fix(s)}
        elif isinstance(v, list):
            # an object about the thing goes; any other object, and every person, loses the sentences that mention it,
            # in every field: "dark hair in soft waves" mustn't take a woman out of the caption
            caption[key] = [{k: s for k, s in ((k, fix(s) if isinstance(s, str) else s) for k, s in o.items()) if s != ""}
                            for o in v if _is_person(o) or not rx.search(o.get("description", ""))]
    return {k: v for k, v in caption.items() if v}


def build(caption, instruction):
    """The prompt string for TextEncodeFibo2: the caption's keys plus edit_instruction."""
    return json.dumps({**caption, "edit_instruction": instruction}, ensure_ascii=False)


def user_message(known):
    known = (known or "").strip()
    return f"Known facts from the user: {known}\n\n{REQUEST}" if known else REQUEST
