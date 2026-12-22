import json

import torch

import comfy.model_management
import comfy.utils
from comfy_api.latest import io, ui

from . import caption, claude_llm, faceid, fibo_fast, perspective, qa, scene, transfer
from .common import CATEGORY, _report, _ui, _batch_prefix, _shape_note


class PerspectiveCorrect(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="PhotoFinishPerspectiveCorrect",
            display_name="Perspective Correct",
            search_aliases=["perspective", "corner pin", "keystone", "warp", "deskew", "rectify", "scan", "crop print", "photo finish"],
            description="Finds the print's corners when you run the workflow and straightens the photo at full resolution. Set corners_mode to manual to choose the crop with the four handles. Connect Load Image directly to see the photo before you run. Auto aspect estimates the print's proportions from perspective and snaps to a standard print size when close.",
            category=CATEGORY + "/restoration",
            inputs=[
                io.Image.Input("image", tooltip="The photo to straighten. Connect Load Image directly to see it in the editor before you run; any other node shows it after one run."),
                # a plain string, so the workflow still loads and runs without js/corner_pin.js, which shows it as the editor
                io.String.Input("corners", default="", socketless=True,
                                tooltip="Drag the handles onto the four corners of the print. Reset puts them back on the frame corners."),
                io.Combo.Input("aspect_ratio", options=list(perspective.ASPECTS), default="auto (recover from perspective)",
                               tooltip="auto (recover from perspective) solves for the print's true shape. A fixed size forces that ratio; orientation follows the corners."),
                io.Float.Input("margin", default=0.0, min=0.0, max=0.2, step=0.005, advanced=True,
                               tooltip="Extra border to keep outside the corners, as a fraction of each side. Useful when the next node crops precisely."),
                # New nodes auto-detect. Keep this last among the widgets and optional so old workflows
                # and API prompts without a mode still use manual corners (corner_pin.js and execute).
                io.Combo.Input("corners_mode", options=perspective.CORNERS_MODES, default="auto: print", optional=True,
                               tooltip="auto: print finds the print against a flat background or trims scan margins. auto: photo inside mount looks for the photo on a cabinet card. Both modes check each image separately and fall back to the handles if detection fails. Choose manual to always use the handles. For flatbed scans, set aspect_ratio to auto (average edge lengths)."),
                io.Mask.Input("mask", optional=True,
                              tooltip="A mask drawn on the image (for example with the mask editor on Load Image), such as Color Only's repair_mask. It comes out of the mask output straightened with the image, so it still lines up."),
                io.Mask.Input("mask_2", optional=True,
                              tooltip="A second mask, such as Color Only's protect_mask, straightened the same way to the mask_2 output."),
            ],
            # masks after report: saved links use output slots 0 and 1
            outputs=[io.Image.Output(), io.String.Output(display_name="report"),
                     io.Mask.Output(display_name="mask", tooltip="The mask input, straightened with the image. Empty when mask isn't connected."),
                     io.Mask.Output(display_name="mask_2", tooltip="The mask_2 input, straightened with the image. Empty when mask_2 isn't connected.")],
            # the prompt, for the file name of the image: see corner_pin_detected in execute
            hidden=[io.Hidden.unique_id, io.Hidden.prompt],
            has_intermediate_output=True,   # a cached run re-sends the report, so the node's box isn't left empty
        )

    @classmethod
    def execute(cls, image, corners, aspect_ratio, margin=0.0, corners_mode="manual", mask=None,
                mask_2=None) -> io.NodeOutput:
        saved = perspective.parse_corners(corners)
        auto = corners_mode != "manual"
        device = comfy.model_management.get_torch_device()
        outs, lines, found = [], [], []
        masks = {}
        for name, m in (("mask", mask), ("mask_2", mask_2)):
            if m is None:
                continue
            m = m[None] if m.dim() == 2 else m   # a MASK is [B, H, W]; some nodes drop the batch
            if len(m) not in (1, len(image)):
                raise ValueError(f"Perspective Correct: {name} holds {len(m)} masks and image {len(image)} photos. "
                                 "Connect one mask for all of them, or one for each photo.")
            # Load Image's placeholder for a photo without a mask is all zero: it warps to zero, without a size note
            if float(m.max()) > 0 and tuple(m.shape[1:]) != tuple(image.shape[1:3]):
                lines.append(f"{name} is {m.shape[2]}x{m.shape[1]}, not the image's size ({image.shape[2]}x"
                             f"{image.shape[1]}): stretched to fit, so check the {name} output lines up")
            masks[name] = m
        warped = {name: [] for name in masks}
        for i, img in enumerate(image):
            img, pts, prefix = img.to(device, torch.float32), saved, _batch_prefix(i, len(image))
            if auto:
                f = perspective.find_print(img, inside_mount=corners_mode == "auto: photo inside mount")
                found.append(f["corners"])
                if f["corners"]:
                    pts = f["corners"]
                    lines.append(f"{prefix}auto: {f['reason']} (confidence {f['confidence']:.2f})")
                else:
                    used = "the full frame" if saved == perspective.FULL else "the saved corners"
                    lines.append(f"{prefix}auto: {f['reason']}, used {used}")
            mine = {name: m[i if len(m) > 1 else 0] for name, m in masks.items()}
            mine = {name: m for name, m in mine.items() if float(m.max()) > 0}
            out, info = perspective.warp(img, pts, aspect_ratio, margin, [m.to(device) for m in mine.values()])
            mine = dict(zip(mine, info.get("masks", [])))
            w, h = info["size"]
            line = f"{prefix}{w}x{h}, aspect {max(info['ratio'], 1 / info['ratio']):.3f} ({info['method']})"
            if outs and out.shape != outs[0].shape:   # one batch, one size: each photo's own corners give its own
                fh, fw = outs[0].shape[:2]
                if abs(w / h - fw / fh) > 0.03 * fw / fh:   # a few pixels off can be resized; a different shape can't
                    raise ValueError(f"Perspective Correct: in auto corners mode, photo {i + 1} of the batch comes out "
                                     f"{w}x{h} and photo 1 {fw}x{fh}, and one batch holds one size. Load them one at "
                                     "a time, for example with Load Photo From Folder, or use manual corners.")
                out = comfy.utils.common_upscale(out.movedim(-1, 0)[None], fw, fh, "bicubic", "disabled")[0].movedim(0, -1).clamp(0, 1)
                mine = {name: comfy.utils.common_upscale(m[None, None], fw, fh, "bilinear", "disabled")[0, 0].clamp(0, 1)
                        for name, m in mine.items()}
                line += f", resized to {fw}x{fh} to match the batch's first image"
            outs.append(out.to(comfy.model_management.intermediate_device(), image.dtype))
            for name in warped:   # an empty mask stays empty: zero at the output size
                warped[name].append(mine[name] if name in mine else torch.zeros(out.shape[:2], device=out.device))
            lines.append(line)
        rep_text = _report(cls, lines)
        extra = {"corner_pin_source": [ui.PreviewImage(image[:1, ..., :3], cls=cls).values[0]]}
        if auto:   # a separate key, so the editor can draw what was found without it becoming the saved corners. The
            # photo's size and file let it draw them only over this photo, not one picked in Load Image since the run
            extra["corner_pin_detected"] = [{"mode": corners_mode, "corners": found[0],
                                             "size": [image.shape[2], image.shape[1]],
                                             "file": perspective.source_file(cls.hidden.prompt, cls.hidden.unique_id)}]
        inter = outs[0].device
        mask_outs = [torch.stack(warped[name]).to(inter, torch.float32) if name in warped
                     else torch.zeros(len(outs), *outs[0].shape[:2], device=inter) for name in ("mask", "mask_2")]
        return io.NodeOutput(torch.stack(outs), rep_text, *mask_outs, ui=_ui(rep_text, extra))


class DescribeSceneColors(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="PhotoFinishDescribeSceneColors",
            display_name="Describe Scene Colors",
            search_aliases=["scene colors", "describe image", "caption", "vision prompt", "auto prompt", "photo finish"],
            description="Asks a vision model for the natural colors of the photo's setting (\"blue sky, green lawn, clear water\") and never its people or subjects. A filter drops any phrase about people, animals, clothing, painted surfaces or vehicles, and a yes/no check confirms sky, clouds, water and snow before they're kept, since models add those by reflex. It also detects flat padded borders (from Pad Image, for outpainting), describes the photo without them, and adds an instruction to extend the scene into them. Outputs text to append to the prompt, or nothing.",
            category=CATEGORY + "/restoration",
            inputs=[
                io.Clip.Input("clip", tooltip="A vision-language model from Load CLIP, e.g. qwen3.5_9b_w4a8_gptq."),
                io.Image.Input("image", tooltip="The photo as it goes to the restore model (cropped)."),
                io.String.Input("prefix", default="Natural colors of the setting: ",
                                tooltip="Text before the color phrases in the output sentence."),
                io.Boolean.Input("verify", default=True, advanced=True,
                                 tooltip="Confirm sky, clouds, water and snow with a yes/no question before keeping them."),
                io.Float.Input("megapixels", default=0.5, min=0.1, max=2.0, step=0.05, advanced=True,
                               tooltip="Size the photo is shrunk to for the vision model. Colors of large areas don't need more."),
                io.Int.Input("max_phrases", default=6, min=1, max=12, advanced=True,
                             tooltip="Most color phrases to keep, largest areas first."),
                io.String.Input("instructions", default=caption.label("Color prompt: the system prompt that asks for the setting's colors.") + scene.INSTRUCTIONS, multiline=True, advanced=True,
                                tooltip="System prompt for the vision model."),
                io.Boolean.Input("detect_borders", default=True,
                                 tooltip="Find flat padded borders (Pad Image) and add an instruction to extend the scene into them."),
                io.String.Input("outpaint_instruction", default=caption.label("Outpaint text: added to the prompt when padding is found.") + scene.OUTPAINT, multiline=True, advanced=True,
                                tooltip="Added when padding is found. {color} becomes gray, black, white or solid-colored; {where} becomes 'around all four edges', 'along the top and bottom', and so on."),
            ],
            outputs=[io.String.Output(display_name="scene_prompt"), io.String.Output(display_name="report")],
            hidden=[io.Hidden.unique_id],
            has_intermediate_output=True,   # a cached run re-sends the report, so the node's box isn't left empty
        )

    @classmethod
    def execute(cls, clip, image, prefix, verify=True, megapixels=0.5, max_phrases=6,
                instructions=scene.INSTRUCTIONS, detect_borders=True, outpaint_instruction=scene.OUTPAINT) -> io.NodeOutput:
        from comfy_extras.nodes_textgen import TextGenerateV2

        img = image[:1]
        pad = scene.detect_padding(img[0, ..., :3].float()) if detect_borders else None
        if pad:  # the vision model sees the photo, not the band
            img = scene.crop_padding(img[0], pad)[None]
        h, w = img.shape[1:3]
        scale = min(1.0, (megapixels * 1024 * 1024 / (h * w)) ** 0.5)
        if scale < 1:
            img = comfy.utils.common_upscale(img.movedim(-1, 1), max(28, round(w * scale)), max(28, round(h * scale)),
                                             "area", "disabled").movedim(1, -1)

        def ask(question, system="", max_length=96):
            out = TextGenerateV2.execute(clip=clip, prompt=question, max_length=max_length,
                                         sampling_mode={"sampling_mode": "off"}, images={"image1": img},
                                         thinking=False, use_default_template=True, mtp="auto", system_prompt=system)
            return out.result[0]

        raw = ask(scene.REQUEST, caption.strip_label(instructions))
        kept, dropped = scene.screen(scene.parse(raw), max_phrases)
        if verify:
            answers = {}
            confirmed = []
            for p in kept:
                checks = scene.needs_check(p)
                for c in checks:
                    if c not in answers:
                        answers[c] = scene.is_yes(ask(scene.VERIFY[c][1], max_length=4))
                failed = [c for c in checks if not answers[c]]
                if failed:
                    dropped.append((p, f"not confirmed: no {failed[0]} in the photo"))
                else:
                    confirmed.append(p)
            kept = confirmed

        text = scene.format_prompt(kept, prefix)
        lines = [f"model: {raw.strip() or '(empty)'}", f"kept: {', '.join(kept) or 'nothing'}"]
        if image.shape[0] > 1:
            lines.append("batch: only the first image was used")
        lines += [f"dropped: {p} ({why})" for p, why in dropped]
        if pad:
            text = " ".join(t for t in (text, scene.outpaint_instruction(pad, caption.strip_label(outpaint_instruction))) if t)
            sides = ", ".join(f"{k} {v}px" for k, v in pad["sides"].items())
            lines.append(f"padding: {scene.color_name(pad['color'])}, {sides} (outpaint instruction added)")
        elif detect_borders:
            lines.append("padding: none found")
        rep_text = _report(cls, lines)
        return io.NodeOutput(text, rep_text, ui=_ui(rep_text))


# js/claude_settings.js hides every claude_* widget unless provider is claude, so a new Claude setting needs that prefix
def _provider_inputs():
    return [
        io.Combo.Input("provider", options=claude_llm.PROVIDERS, default=claude_llm.PROVIDERS[0],
                       tooltip="Who writes the prompt: the local vision model on the clip input, or Claude through the Anthropic API (needs an API key in ComfyUI/user/anthropic_api_key.txt, or the ANTHROPIC_API_KEY environment variable; billed to that key's account)."),
        io.Combo.Input("claude_model", options=claude_llm.MODELS, default=claude_llm.DEFAULT_MODEL,
                       tooltip="Claude model, when provider is claude. USD per million tokens in / out: "
                               + ", ".join(f"{m.removeprefix('claude-')} {i:g} / {o:g}" for m, (i, o) in claude_llm.PRICES.items())
                               + ". The report gives each run's cost. opus-5-6 was the most accurate on the sample prints. haiku-5-5 often left clothing or the background out. opus-5-6 and fable-5-2 need Anthropic's standard 30-day data retention."),
        io.Combo.Input("claude_effort", options=claude_llm.EFFORTS, default="medium",
                       tooltip="How hard Claude thinks before answering. medium suits prompt writing; higher costs more and takes longer."),
        io.String.Input("claude_model_custom", default="", advanced=True,
                        tooltip="Any other Claude model ID; overrides claude_model when filled in."),
    ]


def _claude_session(provider, claude_model, claude_effort, claude_model_custom):
    if provider != "claude":
        return None
    return claude_llm.Session((claude_model_custom or "").strip() or claude_model, claude_effort)


# ComfyUI leaves an unconnected optional input out of the call (so it gets this default) and passes None for a connected
# lazy one that hasn't run yet. Ask only for the second: asking for an unconnected input stops the run with ComfyUI's
# internal error, before execute() can say what to connect.
_UNCONNECTED = object()


def _need_clip(provider, clip):
    if provider == "claude" or clip is _UNCONNECTED:
        return []
    return ["clip"] if clip is None else []


class FiboEditPrompt(io.ComfyNode):
    MODES = ["auto", "portrait: describe people", "scene: people undescribed"]

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="PhotoFinishFiboEditPrompt",
            display_name="Fibo Edit Prompt",
            search_aliases=["vgl", "structured caption", "fibo prompt", "edit prompt", "caption", "restore", "repair", "old photo", "photo finish"],
            description="Writes the prompt in the format Fibo 2 was trained on for edits: a structured (VGL) caption of the finished photo plus a short edit instruction. A vision model writes the caption. Close portraits get full detail on clothing and gear; groups and distant people are only mentioned generically, since detailed descriptions of small figures invite invented people. Sky, clouds, water and snow are confirmed with a yes/no check before they're kept. Padded borders get an outpaint instruction. Connect the output to TextEncodeFibo2's prompt. Damage words (stains, scratches, foxing) go in its negative prompt, as in the examples.",
            category=CATEGORY + "/restoration",
            inputs=[
                io.Clip.Input("clip", optional=True, lazy=True,
                              tooltip="A vision-language model from Load CLIP, e.g. qwen3.5_9b_w4a8_gptq. Only loaded when provider is local."),
                io.Image.Input("image", tooltip="The photo as it goes to Fibo."),
                io.String.Input("known_facts", default="", multiline=True,
                                tooltip="Anything you know: colors, clothing, the setting. E.g. \"Brown eyes. Sheepskin flight jacket. Clear light blue sky.\" Overrides the vision model's guesses."),
                io.String.Input("instruction", default=caption.INSTRUCTION, multiline=True,
                                tooltip="The edit, as one imperative instruction. The caption describes the result; this says what to do."),
                io.Combo.Input("subject_detail", options=cls.MODES, default="auto",
                               tooltip="auto: portrait when the largest face spans at least 12% of the short side and at most 3 faces are visible."),
                io.Boolean.Input("verify", default=True, advanced=True,
                                 tooltip="Confirm sky, clouds, water and snow with a yes/no question before keeping them, unless known_facts mentions them."),
                io.Boolean.Input("detect_borders", default=True, advanced=True,
                                 tooltip="Find flat padded borders and add an instruction to extend the scene into them."),
                io.Float.Input("megapixels", default=0.6, min=0.1, max=4.0, step=0.05, advanced=True,
                               tooltip="Size the photo is shrunk to for the local vision model (1 MP = 1024 x 1024). Qwen improves up to about 2 MP, at the cost of time and VRAM. Claude uses claude_megapixels instead."),
                io.String.Input("portrait_instructions", default=caption.PORTRAIT_LABEL + caption.PORTRAIT, multiline=True, advanced=True,
                                tooltip="System prompt for portraits (close faces, people described in full). Used when subject_detail picks portrait."),
                io.String.Input("scene_instructions", default=caption.SCENE_LABEL + caption.SCENE, multiline=True, advanced=True,
                                tooltip="System prompt for groups and scenes (people mentioned only generically). Used when subject_detail picks scene."),
            ] + _provider_inputs() + [
                # last, so UI workflows saved before them keep their widget values in place, and optional, so API
                # prompts saved before them still validate (execute defaults to 2 MP and color)
                io.Float.Input("claude_megapixels", default=2.0, min=0.1, max=round(claude_llm.MAX_MEGAPIXELS, 2), step=0.05,
                               optional=True,
                               tooltip=f"Size the photo is sent to Claude at, when provider is claude (1 MP = 1024 x 1024). More shows Claude finer detail in the scan, which often gives a better prompt, for a few more input tokens: about 2,700 at 2 MP. Claude reads at most about {claude_llm.MAX_MEGAPIXELS:.2f} MP and 2576 px on the long edge. The yes/no sky and water checks use 1 MP at most."),
                io.Combo.Input("output", options=caption.OUTPUTS, default="color", optional=True,
                               tooltip="black and white: Fibo repairs the photo and keeps it black and white, with every tone as light or as dark as in the scan. The caption describes tones instead of colors, and the instruction asks for a black-and-white photograph. Only the built-in instructions switch: ones you've edited are used as written. Leave colors out of known_facts, and take monochrome and sepia out of TextEncodeFibo2's negative prompt (add color tint instead), as example 09 does."),
            ],
            outputs=[io.String.Output(display_name="prompt"), io.String.Output(display_name="report")],
            hidden=[io.Hidden.unique_id],
            has_intermediate_output=True,   # a cached run re-sends the report, so the node's box isn't left empty
        )

    @classmethod
    def check_lazy_status(cls, provider=claude_llm.PROVIDERS[0], clip=_UNCONNECTED, **kwargs):
        return _need_clip(provider, clip)

    @classmethod
    def execute(cls, image, known_facts, instruction, subject_detail, verify=True, detect_borders=True,
                megapixels=0.6, portrait_instructions=caption.PORTRAIT, scene_instructions=caption.SCENE, clip=None,
                provider=claude_llm.PROVIDERS[0], claude_model=claude_llm.DEFAULT_MODEL, claude_effort="medium",
                claude_model_custom="", claude_megapixels=2.0, output="color") -> io.NodeOutput:
        import re
        from comfy_extras.nodes_textgen import TextGenerateV2

        bot = _claude_session(provider, claude_model, claude_effort, claude_model_custom)
        if bot is None and clip is None:
            raise ValueError("Fibo Edit Prompt: connect a vision model to clip, or set provider to claude.")

        device = comfy.model_management.get_torch_device()
        img = image[0, ..., :3].to(device, torch.float32)
        lines = []
        bw = output == "black and white"
        portrait_system = caption.strip_label(portrait_instructions)
        scene_system = caption.strip_label(scene_instructions)
        instruction, instruction_edited = caption.instruction_for(instruction, bw)
        if bw:
            edited = [name for name, text, default in (("portrait instructions", portrait_system, caption.PORTRAIT),
                                                       ("scene instructions", scene_system, caption.SCENE)) if text != default]
            edited += ["instruction"] if instruction_edited else []
            portrait_system = caption.PORTRAIT_BW if portrait_system == caption.PORTRAIT else portrait_system
            scene_system = caption.SCENE_BW if scene_system == caption.SCENE else scene_system
            lines.append("output: black and white" + (f" (your {', '.join(edited)} used as written)" if edited else ""))
        pad = scene.detect_padding(img) if detect_borders else None
        if pad:
            img = scene.crop_padding(img, pad)
            instruction = f"{instruction.strip()} {scene.outpaint_instruction(pad)}"
            lines.append(f"padding: {scene.color_name(pad['color'])} on {', '.join(pad['sides'])} (outpaint instruction added)")
            portrait_system, a = caption.without_writing(portrait_system)
            scene_system, b = caption.without_writing(scene_system)
            if a or b:
                lines.append("writing on the photo left out of the caption, so Fibo doesn't paint a second copy into the extension")

        if subject_detail == "auto":
            portrait, n_faces, largest = faceid.portrait_check(img)
            lines.insert(0, f"mode: {'portrait' if portrait else 'scene'} ({n_faces} face{'s' if n_faces != 1 else ''}, "
                            f"largest {largest * 100:.0f}% of the short side)")
        else:
            portrait = subject_detail.startswith("portrait")
            n_faces = None
            lines.insert(0, f"mode: {'portrait' if portrait else 'scene'} (set by hand)")

        h, w = img.shape[:2]
        k = min(1.0, (megapixels * 1024 * 1024 / (h * w)) ** 0.5)
        small = img[None]
        if k < 1:
            small = comfy.utils.common_upscale(small.movedim(-1, 1), max(28, round(w * k)), max(28, round(h * k)),
                                               "area", "disabled").movedim(1, -1)
        small = small.to(comfy.model_management.intermediate_device())

        def ask(question, system="", max_length=1400, schema=None):
            if bot is not None:
                yes_no = max_length <= 16
                return bot.ask(system, question, img[None], schema, effort="low" if yes_no else None,
                               megapixels=min(claude_megapixels, 1.0) if yes_no else claude_megapixels)
            return TextGenerateV2.execute(clip=clip, prompt=question, max_length=max_length, sampling_mode={"sampling_mode": "off"},
                                          images={"image1": small}, thinking=False, use_default_template=True, mtp="auto",
                                          system_prompt=system).result[0]

        raw = ask(caption.user_message(known_facts), portrait_system if portrait else scene_system,
                  schema=claude_llm.FIBO_CAPTION)
        parsed = caption.parse(raw)
        if parsed is None:
            lines.append("the vision model's reply wasn't valid JSON: using a minimal caption")
            parsed = {"short_description": known_facts.strip() or
                      ("A clean, sharp black-and-white photograph." if bw else "A natural full-color photograph.")}
        dropped, changed, omitted = [], [], []
        cap = caption.sanitize(parsed, portrait, max_people=max(1, n_faces) if (portrait and n_faces) else None,
                               bw=bw, dropped=dropped, changed=changed, omitted=omitted)
        if omitted:
            lines.append("caption omitted " + ", ".join(omitted))
        if dropped:
            lines.append("caption cleanup removed " + ", ".join(dropped))
        if changed:
            lines.append("caption cleanup shortened " + ", ".join(changed))

        if verify:
            known = known_facts.lower()
            for name, (pattern, question) in scene.VERIFY.items():
                pattern = scene.NOT_A_COLOR + pattern
                if re.search(pattern, json.dumps(cap).lower()) and not re.search(pattern, known):
                    if not scene.is_yes(ask(question, max_length=4)):
                        cap = caption.drop_mentions(cap, pattern)
                        lines.append(f"dropped mentions of {name}: not confirmed in the photo")
        if not cap.get("short_description"):
            cap["short_description"] = "A clean, sharp black-and-white photograph." if bw else "A natural full-color photograph."
        people = sum(1 for o in cap.get("objects", []) if "clothing" in o or "pose" in o)
        lines.append(f"caption: {cap.get('short_description', '')}")
        lines.append(f"{len(cap.get('objects', []))} object{'s' if len(cap.get('objects', [])) != 1 else ''} described"
                     + (f", {people} of them people" if portrait else ", people left undescribed"))
        if bot is not None:
            lines.insert(1, bot.summary())
        if image.shape[0] > 1:
            lines.append("batch: only the first image was used")
        rep_text = _report(cls, lines)
        return io.NodeOutput(caption.build(cap, instruction.strip()), rep_text, ui=_ui(rep_text))


class ColorOnly(io.ComfyNode):
    COLORS = ["from the colorized image", "none (black and white)", "print tone (from the original)"]

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="PhotoFinishColorOnly",
            display_name="Color Only",
            search_aliases=["color transfer", "keep original", "detail transfer", "colorize only", "restore", "repair", "old photo", "vintage", "photo finish"],
            description="Builds the result from the original's fine detail at full resolution and the colorized image's color and broad light and shade. Faces keep the original's exact features, expressions and grain; the colorizer only decides colors and exposure. Turn on remove_damage when the colorizer also repaired the photo: dust, scratches, cracks and creases it removed are taken from its result, and the rest of the detail still comes from the original. For a black-and-white repair, connect the repaired image as colorized. Finds where the colorized frame sits in the original by itself, whether the image was stretched or center-cropped for the colorizer.",
            category=CATEGORY + "/restoration",
            inputs=[
                io.Image.Input("original", tooltip="The photo as it went into the colorizer, before any downscaling (e.g. the cropped scan)."),
                io.Image.Input("colorized", tooltip="The colorizer's output (Fibo's VAE Decode)."),
                io.Float.Input("detail_size", default=1.0, min=0.1, max=5.0, step=0.05,
                               tooltip="Detail smaller than this (percent of the short side) comes from the original; broader light and shade from the colorized image. Larger keeps more of the original."),
                io.Float.Input("original_detail", default=1.0, min=0.0, max=1.0, step=0.05, advanced=True,
                               tooltip="1 = all fine detail from the original; 0 = all from the colorized image."),
                io.Boolean.Input("remove_damage", default=False,
                                 tooltip="Take dust, scratches, cracks and creases from the colorized image where it repaired them. Eyes need stronger evidence, so a catchlight isn't mistaken for a speck."),
                io.Float.Input("damage_sensitivity", default=1.0, min=0.25, max=4.0, step=0.05,
                               tooltip="Used when remove_damage is on. Higher finds fainter damage, such as flaking on a white dress, and takes more of the colorized image's detail. Try 1.5 for a badly damaged print."),
                # last, so UI workflows saved before it keep their widget values in place, and optional, so API
                # prompts saved before it still validate (execute treats a missing color as color)
                io.Combo.Input("color", options=cls.COLORS, default=cls.COLORS[0], optional=True,
                               tooltip="none (black and white): the result is neutral gray, for a black-and-white repair (Fibo Edit Prompt's output set to black and white). Light and shade still come from the colorized image and fine detail from the original. print tone (from the original): the same, tinted like the original print (sepia stays sepia), repairs included. Leave Smart Color Balance and Smart Saturation out after it: they would remove or change the tint."),
                io.Mask.Input("repair_mask", optional=True,
                              tooltip="Draw on the original scan (for example with the mask editor on Load Image). The colorized image's detail is used here, as if it were damage the detector found. Works with remove_damage off, for purely manual repairs."),
                io.Mask.Input("protect_mask", optional=True,
                              tooltip="Draw on the original scan. The scan's detail is kept here, whatever remove_damage or repair_mask would take, and a face you protect isn't taken whole from the colorized image."),
                io.Float.Input("edge_transition", default=3.0, min=0.0, max=20.0, step=0.5, optional=True, advanced=True,
                               tooltip="When the original is padded for outpainting: near the padded sides, the scan's grain and paper texture fade out over this distance (percent of the short side), so the new margins join the scan without a seam. Faces near the edge keep the scan's detail when remove_damage is on, and so does anything under protect_mask. 0 = off."),
            ],
            # details after damage: saved links use output slots 0 to 2
            outputs=[io.Image.Output(), io.String.Output(display_name="report"),
                     io.Mask.Output(display_name="damage", tooltip="Where the result took the colorized image's detail: found damage and repair_mask, minus protect_mask (empty when remove_damage is off and repair_mask isn't connected)."),
                     io.String.Output(display_name="details", tooltip="Connect to color_only on QA Gate to mark reconstructed faces and on Web Export to keep the repair details. Includes face locations when remove_damage is on, damage and mask coverage, color mode, padding and alignment.")],
            hidden=[io.Hidden.unique_id],
            has_intermediate_output=True,   # a cached run re-sends the report, so the node's box isn't left empty
        )

    @classmethod
    def execute(cls, original, colorized, detail_size, original_detail=1.0, remove_damage=False,
                damage_sensitivity=1.0, color=None, repair_mask=None, protect_mask=None,
                edge_transition=0.0) -> io.NodeOutput:
        # edge_transition: API prompts saved before it run without the fade. UI workflows saved before it get the
        # widget's default (3) from the frontend, so padded originals there now fade: the seam was the bug.
        device = comfy.model_management.get_torch_device()
        mode = {cls.COLORS[1]: "none", cls.COLORS[2]: "print tone"}.get(color, "colorized")
        # a MASK is [B, H, W]; some nodes drop the batch
        first = lambda m: None if m is None else (m if m.dim() == 2 else m[0]).to(device, torch.float32)
        out, mask, info = transfer.color_only(original[0, ..., :3].to(device, torch.float32),
                                              colorized[0, ..., :3].to(device, torch.float32), detail_size, original_detail,
                                              damage_sensitivity if remove_damage else 0.0, color=mode,
                                              repair_mask=first(repair_mask), protect_mask=first(protect_mask),
                                              edge_transition=edge_transition)
        x, y, w, h = info["region"]
        lines = []
        for name, note in info["mask_notes"].items():
            lines.append(f"{name} is empty, so it was ignored" if note == "empty" else
                         f"{name} is {note}, not the original's size ({original.shape[2]}x{original.shape[1]}): stretched to fit, "
                         "so check the damage output lines up")
        if info["damaged"] is not None:
            if info["faces_taken_whole"]:
                n = info["faces_taken_whole"]
                lines.append(f"{n} face{'s' if n > 1 else ''} mostly lost to damage, taken whole from the colorized image: check {'them' if n > 1 else 'it'} by eye")
            what = "damage" if info["repair"] is None else "damage and repair_mask" if remove_damage else "repair_mask"
            lines.append(f"{what} taken from the colorized image: {100 * info['damaged']:.1f}% of the photo")
        if info["protected"] is not None:
            if info["damaged"] is not None or info["edge"]:   # the edge fade is something to protect from too
                lines.append(f"protect_mask kept the scan's detail on {100 * info['protected']:.1f}% of the photo")
            else:
                lines.append("protect_mask had nothing to protect from: turn on remove_damage or connect repair_mask")
        if info["match"] < 0.2:
            lines.append("the colorized image barely lines up with the original: check that original is the same crop "
                         "that went into the colorizer")
        lines.append(f"{w}x{h} at ({x}, {y}), fit {info['fit']}, alignment {info['match']:.2f} (above 0.2 lines up)"
                     + (f", shift {info['shift_px'][0]:+d},{info['shift_px'][1]:+d} px" if any(info["shift_px"]) else ""))
        if info["padding"]:
            lines.append("padded band filled from the colorized image")
        if info["edge"] and info["edge"]["active"]:   # not when protect_mask cancelled the whole fade
            e = info["edge"]
            lines.append(f"the scan's texture fades out over {e['px']} px from the padded {', '.join(e['sides'])} "
                         f"side{'s' if len(e['sides']) > 1 else ''}")
            if e["faces_kept"]:
                n = e["faces_kept"]
                lines.append(f"{n} face{'s' if n > 1 else ''} near a padded side kept the scan's detail up to the edge")
        if mode == "none":
            lines.append("color: none (black and white)")
        elif mode == "print tone":
            t = info["print_tone"]
            lines.append({"unmeasured": "print tone: nothing left to measure outside damage, repairs and padding, so the result is neutral",
                          "neutral": "print tone: neutral, the original has no tint"}.get(t["kind"]) or
                         f"print tone: {t['kind']}, " + ", ".join(f"a {a:+.3f} b {b:+.3f} in the {r}" for r, a, b in t["parts"]))
        if original.shape[0] > 1 or colorized.shape[0] > 1:
            lines.append("batch: only the first image was used")
        if mask is None:
            mask = torch.zeros(out.shape[:2], device=out.device)
        inter = comfy.model_management.intermediate_device()
        rep_text = _report(cls, lines)
        found = json.dumps(transfer.details(info, mode, damage_sensitivity if remove_damage else 0.0))
        return io.NodeOutput(out[None].to(inter, original.dtype), rep_text, mask[None].to(inter, torch.float32), found,
                             ui=_ui(rep_text))


class FaceIdentityCheck(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="PhotoFinishFaceIdentityCheck",
            display_name="Face Identity Check",
            search_aliases=["identity", "face check", "face similarity", "likeness", "drift", "photo finish"],
            description="Compares every face in the result with the same face in the original (FaceNet embeddings, both in grayscale so colorizing doesn't count) and flags faces that drifted toward someone else. Green = same person, yellow = check, red = likely changed. Faces smaller than min_face are counted but not judged; profiles and covered faces may not be found.",
            category=CATEGORY + "/restoration",
            inputs=[
                io.Image.Input("original", tooltip="The photo before restoration (e.g. the cropped scan)."),
                io.Image.Input("result", tooltip="The finished image."),
                io.Int.Input("min_face", default=96, min=32, max=1024, advanced=True,
                             tooltip="Faces smaller than this (pixels in the original) are too small to judge reliably."),
                io.Float.Input("ok_above", default=qa.OK_ABOVE, min=0.0, max=1.0, step=0.01, advanced=True,
                               tooltip="Similarity at or above this is the same person. Harmless changes (JPEG, blur, noise) score 0.82 to 1.0 on faces this size; different people scored at most 0.58 in testing."),
                io.Float.Input("check_above", default=qa.CHECK_ABOVE, min=0.0, max=1.0, step=0.01, advanced=True,
                               tooltip="Between this and ok_above: worth a look. Below: likely changed."),
            ],
            outputs=[io.Image.Output(display_name="annotated", tooltip="The result with a colored box and score on each face."),
                     io.Float.Output(display_name="lowest_similarity", tooltip="The lowest face score; 0 when a face is missing or added, 1 when there's nothing to judge."),
                     io.String.Output(display_name="report")],
            hidden=[io.Hidden.unique_id],
            has_intermediate_output=True,   # a cached run re-sends the report, so the node's box isn't left empty
            is_output_node=True,
        )

    @classmethod
    def execute(cls, original, result, min_face=96, ok_above=qa.OK_ABOVE, check_above=qa.CHECK_ABOVE) -> io.NodeOutput:
        from PIL import Image, ImageDraw, ImageFont
        import numpy as np

        device = comfy.model_management.get_torch_device()
        faces, small = faceid.compare(original[0, ..., :3].to(device, torch.float32),
                                      result[0, ..., :3].to(device, torch.float32), min_face)
        res = result[0, ..., :3].float().clamp(0, 1).cpu().numpy()
        H, W = res.shape[:2]
        k = min(1.0, 1600 / max(H, W))
        im = Image.fromarray((res * 255).round().astype(np.uint8)).resize((max(1, round(W * k)), max(1, round(H * k))), Image.LANCZOS)
        draw = ImageDraw.Draw(im)
        font = ImageFont.load_default(size=max(14, round(im.width / 28)))  # readable on the node's preview
        for n, f in enumerate(faces, 1):
            s = f["similarity"]
            colr = qa.verdict(s, ok_above, check_above)[1] if s is not None else (230, 230, 230)
            box = [v * k for v in f["box"]]
            draw.rectangle(box, outline=colr, width=max(2, round(im.width / 400)))
            tag = {"face not found in the result": "missing", "face in the result that isn't in the original": "added"}
            label = f"{n}: {qa.score_text(s, ok_above, check_above) if s is not None else tag.get(f['note'], '?')}"
            below = f["note"] == "face in the result that isn't in the original"
            tx = max(2, min(box[0], im.width - draw.textlength(label, font=font) - 2))
            ty = min(im.height - font.size - 4, box[3] + 4) if below else max(0, box[1] - font.size - 4)
            draw.text((tx, ty), label, fill=colr, font=font, stroke_width=2, stroke_fill=(0, 0, 0))
        lines, lowest = qa.face_summary(faces, small, min_face, ok_above, check_above)
        lines += _shape_note(original, result)
        # the summary in a band above the photo (never over a face), short and large enough to read on the node
        missing = sum(f["note"] == "face not found in the result" for f in faces)
        added = sum(f["note"] == "face in the result that isn't in the original" for f in faces)
        sims = [f["similarity"] for f in faces if f["similarity"] is not None]
        heads = [f"{n} face{'s' if n > 1 else ''} {what}" for n, what in ((missing, "missing"), (added, "added")) if n]
        if sims:
            score = min(sims)
            label = qa.score_text(score, ok_above, check_above)
            prefix = "others' lowest" if heads else "lowest"
            heads.append(f"{prefix} {label}: {qa.verdict(score, ok_above, check_above)[0]}")
        if not faces:
            heads.append("no faces large enough" if small else "no faces found")
        if _shape_note(original, result):
            heads.append("not the same crop as original")
        if original.shape[0] > 1 or result.shape[0] > 1:
            heads.append("batch: first image only")
            lines.append("batch: only the first image was used")
        hfont = ImageFont.load_default(size=max(16, round(im.width / 18)))
        rows = []
        for h in heads:
            row = ""
            for word in h.split():
                if row and draw.textlength(f"{row} {word}", font=hfont) > im.width - 24:
                    rows.append(row)
                    row = word
                else:
                    row = f"{row} {word}".strip()
            rows.append(row)
        step = hfont.size + 8
        band = Image.new("RGB", (im.width, im.height + step * len(rows) + 12), (0, 0, 0))
        band.paste(im, (0, step * len(rows) + 12))
        bad = missing or added or not sims
        colr = (235, 60, 50) if (missing or added) else (230, 230, 230) if bad else qa.verdict(min(sims), ok_above, check_above)[1]
        bdraw = ImageDraw.Draw(band)
        for i, row in enumerate(rows):
            bdraw.text((12, 6 + i * step), row, fill=colr, font=hfont)
        im = band
        annotated = torch.from_numpy(np.asarray(im, dtype=np.float32) / 255)[None]
        rep_text = _report(cls, lines)
        return io.NodeOutput(annotated, lowest, rep_text, ui=_ui(rep_text, ui.PreviewImage(annotated, cls=cls).as_dict()))


class FiboFastSampling(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="PhotoFinishFiboFastSampling",
            display_name="Fibo Fast Sampling",
            search_aliases=["fibo fast", "fibo accelerate", "fast sampling", "taylorseer", "cfg cache", "speedup", "photo finish"],
            description="Speeds up Fibo 2.0 sampling and adapts to the step count set in KSampler. Place between Load Diffusion Model and KSampler.",
            category=CATEGORY + "/restoration",
            inputs=[
                io.Model.Input("model", tooltip="Fibo 2.0 diffusion model from Load Diffusion Model."),
                io.Combo.Input(
                    "mode",
                    options=list(fibo_fast.MODES),
                    default=fibo_fast.DEFAULT_MODE,
                    tooltip=(
                        "Balanced uses velocity forecasting and CFG caching. Strict computes more steps directly. "
                        "Fast adds sparse attention when available. Off leaves sampling unchanged. "
                        "Speed estimates come from a 50-step benchmark. You can choose other step counts in KSampler."
                    ),
                ),
            ],
            outputs=[
                io.Model.Output(),
                io.String.Output(display_name="report"),
            ],
            hidden=[io.Hidden.unique_id],
            has_intermediate_output=True,
        )

    @classmethod
    def execute(cls, model, mode=fibo_fast.DEFAULT_MODE) -> io.NodeOutput:
        patched, lines = fibo_fast.apply_fibo_fast(model, mode)
        rep_text = _report(cls, lines)
        return io.NodeOutput(patched, rep_text, ui=_ui(rep_text))


NODES = [PerspectiveCorrect, DescribeSceneColors, FiboEditPrompt, FiboFastSampling, ColorOnly, FaceIdentityCheck]
