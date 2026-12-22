"""No key is stored in the workflow, so keys never end up in the metadata of saved images."""
import base64
import io
import os
import sys

import numpy as np

PROVIDERS = ["local (Qwen via clip)", "claude"]
# On the eight sample prints, Sonnet 5.6 described the photo as accurately as Opus 5.5 for about half the cost.
DEFAULT_MODEL = "claude-sonnet-5-6"
MODELS = [
    "claude-opus-5-6",
    "claude-sonnet-5-6",
    "claude-opus-5-5",
    "claude-sonnet-5-5",
    "claude-haiku-5-5",
    "claude-fable-5-2",
    "claude-opus-5",
    "claude-sonnet-5",
    "claude-opus-4-8",
]
EFFORTS = ["low", "medium", "high", "xhigh", "max"]
PRICES = {  # USD per million tokens (in, out)
    "claude-opus-5-6": (4, 20), "claude-sonnet-5-6": (2, 10),
    "claude-opus-5-5": (4, 20), "claude-sonnet-5-5": (2, 10), "claude-haiku-5-5": (0.1, 0.5),
    "claude-fable-5-2": (8, 40), "claude-opus-5": (5, 25), "claude-sonnet-5": (2, 10), "claude-opus-4-8": (5, 25),
}
# what cached input costs, as a share of the input price: a 5-minute cache write, and a cache read
CACHE_WRITE = 1.25
CACHE_READ = {"claude-fable-5-2": 0.025, "claude-opus-5-6": 0.05, "claude-sonnet-5-6": 0.05, "claude-opus-5-5": 0.05,
              "claude-sonnet-5-5": 0.05}
# models that accept server-side refusal fallbacks in "default" mode
FALLBACK_MODELS = {"claude-opus-5-6", "claude-opus-5-5", "claude-opus-5", "claude-fable-5-2", "claude-fable-5-1",
                   "claude-sonnet-5-6", "claude-sonnet-5-5"}
# Claude 4.7 and later read images up to 2576 px on the long edge (older models 1568) and 4784 visual tokens, one
# per 28 x 28 px patch (about 3.75 MP)
LONG_SIDE = 2576
MAX_PATCHES = 4784
MAX_MEGAPIXELS = MAX_PATCHES * 28 * 28 / (1024 * 1024)   # 3.58 MP, 1 MP = 1024 x 1024


class ClaudeError(RuntimeError):
    pass


KEY_FILE = "anthropic_api_key.txt"


def key_file_path():
    import folder_paths
    return os.path.join(folder_paths.get_user_directory(), KEY_FILE)


def _file_key():
    """The key in ComfyUI/user/anthropic_api_key.txt. Only ComfyUI reads it, unlike ANTHROPIC_API_KEY or an
    `ant auth login` sign-in, which every program using Anthropic's SDK picks up and bills to."""
    try:
        with open(key_file_path(), encoding="utf-8-sig") as f:
            key = f.read().strip()
    except OSError:
        return None
    except UnicodeError as err:
        raise ClaudeError(f"Couldn't read the API key in {key_file_path()}. Save the file as UTF-8 text.") from err
    return key or None


def client():
    """The key file, then the environment; without either, the SDK falls back to `ant auth login`."""
    import anthropic
    key = _file_key()
    if key:
        return anthropic.Anthropic(api_key=key)
    return anthropic.Anthropic()


def fit(width, height, megapixels=None):
    """The size that Claude gets, at most `megapixels` (1 MP = 1024 x 1024), 2576 px on the long edge and 4784
    visual tokens. Larger images would only be shrunk again on Anthropic's side."""
    k = 1.0
    if megapixels:
        k = min(k, (megapixels * 1024 * 1024 / (width * height)) ** 0.5)
    k = min(k, LONG_SIDE / max(width, height))
    w, h = max(28, round(width * k)), max(28, round(height * k))
    while -(-w // 28) * -(-h // 28) > MAX_PATCHES:
        w, h = max(28, int(w * 0.99)), max(28, int(h * 0.99))
    return w, h


def image_block(image, megapixels=None):
    from PIL import Image

    arr = (image[0, ..., :3].clamp(0, 1).cpu().numpy() * 255).round().astype(np.uint8)
    im = Image.fromarray(arr)
    size = fit(im.width, im.height, megapixels)
    if size != im.size:
        im = im.resize(size, Image.LANCZOS)
    image_block.last = im.size
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=92)
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                        "data": base64.standard_b64encode(buf.getvalue()).decode("ascii")}}


def ask(system, user, image=None, model=DEFAULT_MODEL, effort="medium", schema=None, max_tokens=32000,
        megapixels=None):
    """One question to Claude; returns the reply text (JSON text when a schema is given)."""
    try:
        import anthropic
    except ImportError as e:
        requirements = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "requirements.txt")
        raise ClaudeError("The anthropic package isn't installed in ComfyUI's Python. Reinstall Photo Finish from "
                          f'ComfyUI-Manager, or run: "{sys.executable}" -m pip install -r "{requirements}"') from e

    content = ([image_block(image, megapixels)] if image is not None else []) + [{"type": "text", "text": user}]
    output_config = {"effort": effort}
    if schema is not None:
        output_config["format"] = {"type": "json_schema", "schema": schema}
    request = dict(model=model, max_tokens=max_tokens, output_config=output_config,
                   messages=[{"role": "user", "content": content}])
    if system:
        request["system"] = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]
    if model in FALLBACK_MODELS:
        request.update(betas=["server-side-fallback-2026-07-01"], fallbacks="default")
    else:
        request.update(betas=[])
    no_key = (f"No Claude credentials found. Paste an API key into {key_file_path()} (only ComfyUI reads it), or set "
              "the ANTHROPIC_API_KEY environment variable, which other programs on this PC may also use. Or set "
              "provider to local.")
    # input_tokens counts only uncached input: the system prompt is in cache_creation on a first call and in
    # cache_read on a repeat within 5 minutes
    counts = {"input": "input_tokens", "written": "cache_creation_input_tokens", "cached": "cache_read_input_tokens",
              "output": "output_tokens"}
    used = dict.fromkeys(counts, 0)
    try:
        # Models after Claude 5.5 can end a reply that doesn't fit the schema with this stop reason and an HTTP 200.
        # Asking again can work, and both replies are billed.
        for _ in range(2):
            with client().beta.messages.stream(**request) as stream:
                msg = stream.get_final_message()
            for name, field in counts.items():
                used[name] += getattr(msg.usage, field, 0) or 0
            if msg.stop_reason != "schema_enforcement_failed":
                break
    except TypeError as e:  # the SDK only finds out there are no credentials when it builds the request
        if "authentication" in str(e).lower() or "api_key" in str(e):
            raise ClaudeError(no_key) from e
        raise
    except anthropic.AuthenticationError as e:
        raise ClaudeError(f"Claude rejected the API key. Check the key in {key_file_path()} (or ANTHROPIC_API_KEY, if "
                          "you use that); it may have been revoked or mistyped.") from e
    except anthropic.PermissionDeniedError as e:
        raise ClaudeError(f"Claude: this key can't use {model}: {e.message}") from e
    except anthropic.NotFoundError as e:
        raise ClaudeError(f"Claude: unknown model {model!r}: {e.message}") from e
    except anthropic.RateLimitError as e:
        raise ClaudeError(f"Claude rate limit reached; try again shortly: {e.message}") from e
    except anthropic.BadRequestError as e:
        raise ClaudeError(f"Claude rejected the request: {e.message}") from e
    except anthropic.APIStatusError as e:
        raise ClaudeError(f"Claude API error {e.status_code}: {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise ClaudeError("Couldn't reach the Claude API; check the internet connection.") from e

    if msg.stop_reason == "refusal":
        why = getattr(getattr(msg, "stop_details", None), "explanation", None)
        raise ClaudeError(f"Claude declined this request{': ' + why if why else ''}. Switch the provider to local for this photo.")
    if msg.stop_reason == "schema_enforcement_failed":
        raise ClaudeError(f"{model} replied twice without a usable caption. Run again, or choose another claude_model.")
    if msg.stop_reason == "max_tokens":
        raise ClaudeError(f"Claude ran out of room ({max_tokens} tokens); lower the effort and try again.")
    text = "".join(b.text for b in msg.content if b.type == "text").strip()
    if not text:
        raise ClaudeError("Claude returned an empty reply.")
    ask.last = {"model": getattr(msg, "model", model), **used}
    return text


ask.last = {}


class Session:

    def __init__(self, model, effort):
        self.model, self.effort = model, effort
        self.calls = self.tokens_in = self.tokens_out = 0
        self.price_in = 0.0
        self.image_size = None

    def ask(self, system, user, image=None, schema=None, effort=None, megapixels=None):
        text = ask(system, user, image, self.model, effort or self.effort, schema, megapixels=megapixels)
        if image is not None:   # report the largest image sent, not a later 1 MP yes/no check
            if self.image_size is None or image_block.last[0] * image_block.last[1] > self.image_size[0] * self.image_size[1]:
                self.image_size = image_block.last
        self.calls += 1
        fresh, written, cached = (ask.last.get(k, 0) for k in ("input", "written", "cached"))
        self.tokens_in += fresh + written + cached
        self.price_in += fresh + written * CACHE_WRITE + cached * CACHE_READ.get(self.model, 0.1)
        self.tokens_out += ask.last.get("output", 0)
        return text

    def summary(self):
        price = PRICES.get(self.model)
        cost = f", about ${(self.price_in * price[0] + self.tokens_out * price[1]) / 1e6:.3f}" if price else ""
        seen = f", image sent at {self.image_size[0]} x {self.image_size[1]}" if self.image_size else ""
        return (f"Claude {self.model} ({self.effort} effort): {self.calls} call{'s' if self.calls != 1 else ''}, "
                f"{self.tokens_in} tokens in / {self.tokens_out} out{cost}{seen}")


def _strict(props, required=None):
    return {"type": "object", "properties": props, "required": list(required if required is not None else props),
            "additionalProperties": False}


S = {"type": "string"}
FIBO_CAPTION = _strict({
    "short_description": S,
    "objects": {"type": "array", "items": _strict(
        {k: S for k in ("description", "location", "relative_size", "shape_and_color", "texture", "appearance_details",
                        "relationship", "orientation", "pose", "expression", "clothing", "action", "gender",
                        "skin_tone_and_texture")},
        required=["description", "location", "shape_and_color", "texture"])},
    "background_setting": S,
    "lighting": _strict({"conditions": S, "direction": S, "shadows": S}),
    "aesthetics": _strict({"composition": S, "color_scheme": S, "mood_atmosphere": S}),
    "photographic_characteristics": _strict({"depth_of_field": S, "focus": S, "camera_angle": S, "lens_focal_length": S}),
    "context": S,
})


image_block.last = None
