import json
import os
from contextlib import suppress

import torch

from PIL import Image
from PIL.PngImagePlugin import PngInfo

import comfy.model_management
import comfy.utils
from comfy_api.latest import io, ui

from . import batch, delivery, faceid, qa, restorations
from . import review as review_queue
from .common import CATEGORY, _report, _ui, _shape_note, photo_id


ReviewType = io.Custom("PHOTOFINISH_REVIEW")


class OutputNames(io.ComfyNode):
    STAGES = [("before", "1_before"), ("after", "2_after"), ("video_frame", "3_video_frame"), ("video", "4_video")]
    WORK = [("fibo", "fibo"), ("hires", "hires")]

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="PhotoFinishOutputNames",
            display_name="Output Names",
            search_aliases=["filename", "prefix", "output folder", "save names", "photo finish"],
            description="Filename prefixes that keep each photo's outputs together: <folder>/<photo>/<photo>_1_before, _2_after, _3_video_frame, _4_video, _5_video_upscaled, with intermediate passes in <folder>/<photo>/work/ and web-ready files in <folder>/<photo>/web/. _2_review is for a result that QA Gate held back in a batch. Connect each output to a save node's filename_prefix.",
            category=CATEGORY + "/pipeline",
            inputs=[
                io.String.Input("photo_name", default="",
                                tooltip="A short name for this photo, e.g. \"maurice-1952\". Lowercased, accents dropped (é becomes e), and anything other than letters and digits becomes a dash. While it's the name of the file in Load Image, picking another photo changes it too. Empty: a short code from the image's content, the same every time for the same photo."),
                io.String.Input("folder", default="photo_finish", tooltip="Folder inside ComfyUI's output folder."),
                io.Image.Input("image", optional=True, tooltip="The original photo, for the automatic name."),
            ],
            outputs=[io.String.Output(display_name=n, tooltip=tip) for (n, _), tip in zip(cls.STAGES + cls.WORK, [
                         "<photo>_1_before: the straightened, cropped scan.",
                         "<photo>_2_after: the finished photo.",
                         "<photo>_3_video_frame: the frame the video starts from.",
                         "<photo>_4_video: the video's first pass.",
                         "work/<photo>_fibo: the restore model's raw result.",
                         "work/<photo>_hires: an intermediate hi-res pass."])]
                    + [io.String.Output(display_name="photo_id", tooltip="The photo's name on its own, e.g. for a caption."),
                       io.String.Output(display_name="web", tooltip="web/<photo>: connect to Web Export's prefix."),
                       io.String.Output(display_name="video_upscaled", tooltip="<photo>_5_video_upscaled: the final video."),
                       io.String.Output(display_name="review", tooltip="<photo>_2_review: a result QA Gate held back in a batch.")],
            hidden=[io.Hidden.unique_id, io.Hidden.prompt],
            has_intermediate_output=True,   # a cached run re-sends the report, so the node's box isn't left empty
        )

    @classmethod
    def fingerprint_inputs(cls, photo_name=None, **kwargs):
        # A literal photo name cannot be a direct loader pair.
        return batch.output_guard(cls.hidden.unique_id).fingerprint() if photo_name is None else False

    @classmethod
    def execute(cls, photo_name, folder, image=None) -> io.NodeOutput:
        pid = photo_id(photo_name, image)
        root = delivery.output_subfolder(folder, "Output Names: folder")
        lines = [f"{root}/{pid}/"]
        if image is not None and batch.from_loader(cls.hidden.prompt, cls.hidden.unique_id):
            import folder_paths

            directory = os.path.join(folder_paths.get_output_directory(), *root.split("/"), pid)
            try:
                if not batch.reserve_source(directory, pid, image, batch.output_guard(cls.hidden.unique_id)):
                    lines.append(batch.UNVERIFIED)
            except batch.SourceConflict as error:
                raise ValueError(f"Output Names: {error} in {root}/{pid}. Choose a different batch output folder.") from error
        names = [f"{root}/{pid}/{pid}_{s}" for _, s in cls.STAGES] + [f"{root}/{pid}/work/{pid}_{s}" for _, s in cls.WORK]
        return io.NodeOutput(*names, pid, f"{root}/{pid}/web/{pid}", f"{root}/{pid}/{pid}_5_video_upscaled",
                             f"{root}/{pid}/{pid}_2_review", ui=_ui(_report(cls, lines)))


def _running_prompt():
    """Read only this job. ComfyUI withholds the hidden prompt and linked values
    from fingerprint_inputs, but the queue still has the submitted graph."""
    try:
        from comfy_execution.utils import get_executing_context
        from server import PromptServer

        context = get_executing_context()
        running, _ = PromptServer.instance.prompt_queue.get_current_queue_volatile()
        return next((item[2] for item in running if item[1] == context.prompt_id), {})
    except (ImportError, AttributeError):
        return {}


class LoadPhotoFromFolder(io.ComfyNode):
    SHARED_NOTES = "_folder.txt"
    EXTENSIONS = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".bmp")

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="PhotoFinishLoadPhotoFromFolder",
            display_name="Load Photo From Folder",
            search_aliases=["batch", "folder", "shoebox", "load images", "next image", "review queue", "resume", "photo finish"],
            description="Loads one photo per run from a folder, in name order. Queue folder lines up a run for every photo, or with only on not finished, for each one that still needs it. With Run, index goes up by one after each run. A text file next to a photo with the same name (photo.txt for photo.jpg) comes out as notes, e.g. for Fibo Edit Prompt's known facts. Facts about every photo go in _folder.txt. only can skip photos the batch has already saved, or pick up the ones QA Gate held for review.",
            category=CATEGORY + "/pipeline",
            inputs=[
                io.String.Input("folder", default="shoebox",
                                tooltip="A folder inside ComfyUI's input folder (e.g. shoebox for ComfyUI/input/shoebox), or a full path. Blank: the input folder itself."),
                io.Int.Input("index", default=0, min=0, max=100000, control_after_generate=io.ControlAfterGenerate.increment,
                             tooltip="Which photo Run loads, counting from 0 in name order. Queue folder and review queue ignore it."),
                # optional, so API prompts saved before them still validate
                io.Combo.Input("only", options=[*delivery.BATCH_ONLY, review_queue.MODE], default="every photo", optional=True,
                               tooltip="every photo: load each photo. not finished: check the saved files on each run. Skip finished photos and readable held takes. Retry a damaged newest take or one marked for retake. held for review: check just the photo at index. review queue: go directly to the next held photo, ignoring index. Connect review to QA Gate to skip or advance after saving."),
                io.String.Input("output_folder", default="photo_finish", optional=True,
                                tooltip="Where only looks for saved results: Output Names' folder, inside ComfyUI's output folder. Connect photo_name to Output Names so the names match, and the image too: a file name with no letters or digits, such as 写真.jpg, is named from the image."),
            ],
            outputs=[io.Image.Output(), io.String.Output(display_name="photo_name", tooltip="The file name without its extension, for Output Names. A suffix keeps photos that would share an output folder separate."),
                     io.String.Output(display_name="notes", tooltip="The text of _folder.txt, if the folder has one, then of the text file with the photo's name. Empty without either."),
                     io.String.Output(display_name="report"),
                     io.Image.Output(display_name="held_take", tooltip="In held for review or review queue mode, the newest _2_review take. Connect to QA Gate's image to review without sampling again."),
                     io.String.Output(display_name="held_color_only", tooltip="Color Only's details from the held PNG, if present. Connect to color_only on QA Gate and Web Export when reviewing saved takes."),
                     ReviewType.Output(display_name="review", tooltip="In review queue mode, connect to QA Gate's review input along with held_take to image. Includes the filename, progress and original hold reasons."),
                     io.Image.Output(display_name="review_original", tooltip="The saved _1_before crop verified against the held take, or the raw scan if no match was found. Use has_saved_crop to run Perspective Correct only on the fallback scan."),
                     io.Boolean.Output(display_name="has_saved_crop", tooltip="True when review_original is the exact saved crop for this take. Use an If/Else Switch as in Example 10.")],
            hidden=[io.Hidden.unique_id],
            accept_all_inputs=True,  # the editor sends batch_run on the prompt only, never as a saved widget
            has_intermediate_output=True,
        )

    @classmethod
    def _files(cls, folder, allow_empty=False):
        import folder_paths
        base = folder_paths.get_input_directory()
        path = folder.strip().strip("\"'")  # Windows' Copy as path adds quotes
        path = path if os.path.isabs(path) else os.path.join(base, path)
        if not os.path.isdir(path):
            if allow_empty:
                raise FileNotFoundError(f"Batch Status: no folder at {path}. Set folder to your scans or open Example 07 to copy the samples.")
            raise FileNotFoundError(f"Load Photo From Folder: no folder at {path}")
        names = sorted((n for n in os.listdir(path) if not n.startswith("._") and n.lower().endswith(cls.EXTENSIONS)), key=lambda n: (n.lower(), n))
        if not names and not allow_empty:
            raise FileNotFoundError(f"Load Photo From Folder: no photos in {path}")
        return path, names, delivery.batch_photo_names(tuple(names))

    @classmethod
    def _photo_dir(cls, f, photo_name, output_folder):
        import folder_paths

        root = delivery.output_subfolder(output_folder, "Load Photo From Folder: output_folder")
        pid = delivery.photo_slug(photo_name) or photo_id(photo_name, batch.read_scan(f))
        output_dir = os.path.join(folder_paths.get_output_directory(), *root.split("/"))
        return root, pid, output_dir, os.path.join(output_dir, pid)

    @classmethod
    def _saved(cls, f, photo_name, output_folder, damaged=None, *, review_only=False):
        root, pid, output_dir, photo_dir = cls._photo_dir(f, photo_name, output_folder)
        saved = batch.inspect_photo(photo_dir, pid, f, damaged, review_only=review_only)
        if not review_only:  # the queue reads its own list
            saved["retake"] = review_queue.wants_retake(f, output_dir, photo_dir, saved)
        return f"{root}/{pid}", photo_dir, saved

    @classmethod
    def runs_needed(cls, folder, only, output_folder, start=0):
        """What Queue folder has to run (photo_finish/routes.py)."""
        path, names, photo_names = cls._files(folder)
        root = delivery.output_subfolder(output_folder, "Load Photo From Folder: output_folder")

        def photo(i):
            return os.path.join(path, names[i]), photo_names[i], root

        saved_at = (lambda i: cls._saved(*photo(i))) if only == "not finished" else None
        return batch.runs_needed(names, saved_at, start, lambda i: batch.own_seeds(cls._photo_dir(*photo(i))[-1]))

    @staticmethod
    def _primitive(prompt, value, kind):
        if isinstance(value, list):
            source = prompt.get(str(value[0]), {})
            if source.get("class_type") != kind or value[1] != 0:
                return None
            return source.get("inputs", {}).get("value")
        return value

    @classmethod
    def fingerprint_inputs(cls, folder, index, only="every photo", output_folder=None, **kwargs):
        batch_run = kwargs.get("batch_run")
        if only not in ("every photo", "not finished"):
            # Review also needs to see changed source records, even when the take hasn't changed.
            return float("nan")
        if folder is None or index is None:
            prompt = _running_prompt()
            inputs = prompt.get(str(cls.hidden.unique_id), {}).get("inputs", {})
            if folder is None:
                folder = cls._primitive(prompt, inputs.get("folder"), "PrimitiveString")
            if index is None:
                index = cls._primitive(prompt, inputs.get("index"), "PrimitiveInt")
            if not isinstance(folder, str) or not isinstance(index, int) or index < 0:
                return float("nan")
        try:
            path, names, photo_names = cls._files(folder)
        except FileNotFoundError:
            return f"{folder}|{index}|missing"
        if index >= len(names):
            return f"{folder}|{index}|done"
        f = os.path.join(path, names[index])
        if only == "not finished" and not cls._can_reuse_load(batch_run, output_folder, f, photo_names[index]):
            return float("nan")
        notes = "|".join(f"{name}:{os.stat(os.path.join(path, name)).st_mtime_ns}" for name in cls._notes_files(path, names[index]))
        stamp = batch.file_stamp(f)
        return f"{f}|{photo_names[index]}|{stamp}|{notes}|{batch_run}"

    @classmethod
    def _notes_files(cls, path, name):
        """The text files that say something about this photo: the folder's first, then its own."""
        own = os.path.splitext(name)[0] + ".txt"
        return [n for n in dict.fromkeys((cls.SHARED_NOTES, own)) if os.path.isfile(os.path.join(path, n))]

    @classmethod
    def _can_reuse_load(cls, batch_run, output_folder, scan, photo_name):
        # Existing API clients can still opt into an exact replay with their own
        # unique batch_run. Editor runs recheck disk except on a gate button.
        if batch_run and not str(batch_run).startswith("resume-"):
            return True
        prompt = _running_prompt() if batch_run or output_folder is None else {}
        if batch_run and cls._is_replay(prompt):
            return True
        loader = prompt.get(str(cls.hidden.unique_id), {})
        if output_folder is None:
            # Example 07 shares one PrimitiveString between both nodes. If a
            # dynamic link can't be resolved here, let execute check it normally.
            link = loader.get("inputs", {}).get("output_folder", "photo_finish")
            link = cls._primitive(prompt, link, "PrimitiveString")
            if not loader or not isinstance(link, str):
                return False
            output_folder = link
        try:
            _, directory, saved = cls._saved(scan, photo_name, output_folder)
            return delivery.batch_skip("not finished", saved, directory) is None
        except batch.READ_ERRORS:
            return False  # execute reports a source conflict or an unreadable file

    @classmethod
    def _is_replay(cls, prompt):
        """A QA Gate button runs the photo on screen again (js/qa_gate.js)."""
        return prompt.get(str(cls.hidden.unique_id), {}).get("_meta", {}).get("photo_finish_replay") is True

    @classmethod
    def execute(cls, folder, index, only="every photo", output_folder="photo_finish", **kwargs) -> io.NodeOutput:
        from comfy_execution.graph_utils import ExecutionBlocker

        path, names, photo_names = cls._files(folder)
        review = image = None
        if only == review_queue.MODE:
            import folder_paths

            root = delivery.output_subfolder(output_folder, "Load Photo From Folder: output_folder")
            output_dir = os.path.join(folder_paths.get_output_directory(), *root.split("/"))
            review, image, loaded_take, message = review_queue.next_review(
                path, names, output_dir,
                lambda i: cls._saved(os.path.join(path, names[i]), photo_names[i], root, review_only=True),
                batch.read_scan)
            if not review:
                return io.NodeOutput(*[ExecutionBlocker(None)] * 9, ui=_ui(message, {"review_done": [message]}))
            index = review.index
        if index >= len(names):
            done = "the only photo is done" if len(names) == 1 else f"all {len(names)} photos are done (they're 0 to {len(names) - 1})"
            raise ValueError(f"Load Photo From Folder: {done}, and index is {index}. Set index back to 0 to start again.")
        head, stem = f"photo {index + 1} of {len(names)}: {names[index]}", os.path.splitext(names[index])[0]
        f, photo_name = os.path.join(path, names[index]), photo_names[index]
        held, held_color_only, lines = ExecutionBlocker(None), "", []
        take = crop = None
        if photo_name != stem:
            lines.append(f"using {photo_name} to keep this photo's results separate")
        if review:
            take = review.take
            lines.append(f"Reviewing {review.position} of {review.total}, {review.remaining} remaining")
            lines.append(f"held take: {os.path.basename(take)}")
        elif only != "every photo":
            try:
                where, photo_dir, saved = cls._saved(f, photo_name, output_folder)
            except batch.SourceConflict as error:
                rep_text = _report(cls, [f"{head}, {error}. No files changed.",
                                         "Check the input folder or choose another batch output folder."])
                return io.NodeOutput(*[ExecutionBlocker(None)] * 9, ui=_ui(rep_text))
            if saved.get("unverified"):
                lines.append(batch.UNVERIFIED)
            skip = delivery.batch_skip(only, saved, photo_dir)
            # The gate's photo is usually still cached, but ComfyUI drops results when RAM runs low. By then its take is
            # saved, which mustn't make the button skip it.
            replay = only == "not finished" and kwargs.get("batch_run") and cls._is_replay(_running_prompt())
            if skip and not replay:
                if batch.newer_hold(photo_dir, saved):
                    lines.append("Newer held take. The finished photo stays unless you approve the new one in Example 10.")
                found = saved["after"] or saved["review"]
                lines[:0] = [f"{head}, {skip}, skipped",
                             (f"saved: {where}/{found[-1]}" if found else f"nothing saved in {where}/")
                             + {"held for review": "; open Example 10 to review it",
                                # a finished photo needs no review, so the hint is only for a batch's resume
                                "already finished": "; set only to every photo to run it again" if only == "not finished" else ""
                                }.get(skip, "")]
                rep_text = _report(cls, lines)
                return io.NodeOutput(*[ExecutionBlocker(None)] * 9, ui=_ui(rep_text))
            if only == "not finished" and saved["review"] and not replay:
                why = "marked for retake" if saved["retake"] else f"Could not read {saved['review'][-1]}"
                lines.append(f"{why}. Generating a new take.")
            if only == "held for review":
                take = os.path.join(photo_dir, saved["review"][-1])
                n = len(saved["review"])
                lines.insert(0, f"held take: {where}/{saved['review'][-1]}" + (f" (the newest of {n})" if n > 1 else ""))
        if take:
            try:
                held, held_color_only, reasons, before = loaded_take if review else batch.read_scan(take, with_details=True)
            except batch.READ_ERRORS:
                message = _report(cls, [head, f"Could not read {os.path.basename(take)}. Check the file and try again."])
                return io.NodeOutput(*[ExecutionBlocker(None)] * 9, ui=_ui(message))
            crop, name = delivery.matching_crop(os.path.dirname(take), before)
            if review:
                if review.unverified:
                    lines.append(batch.UNVERIFIED)
                if review.warning:
                    lines.append(review.warning)
                review.reasons = reasons
                review.crop_key = before if crop is not None else None
            if name:
                lines.append(f"verified saved crop: {name}")
            else:
                why = "no matching _1_before PNG" if before else "no crop fingerprint in this take"
                lines.append(f"using the input scan: {why}")
        if image is None:
            image = batch.read_scan(f)
        notes = {}
        for name in cls._notes_files(path, names[index]):
            with open(os.path.join(path, name), encoding="utf-8-sig", errors="replace") as file:
                notes[name] = file.read().strip()
        used = [name for name, text in notes.items() if text]
        notes = "\n".join(notes[name] for name in used)
        lines = [f"{head} ({image.shape[2]}x{image.shape[1]})",
                 f"notes: {' + '.join(used)}" if used else f"no notes ({stem}.txt, or {cls.SHARED_NOTES} for every photo)"] + lines
        rep_text = _report(cls, lines)
        return io.NodeOutput(image, photo_name, notes, rep_text, held, held_color_only, review,
                             crop if crop is not None else image, crop is not None, ui=_ui(rep_text))


class BatchStatus(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="PhotoFinishBatchStatus",
            display_name="Batch Status",
            search_aliases=["batch report", "progress", "shoebox", "missing exports", "photo finish"],
            description="Check a folder of scans against its batch results. Reads saved files without restoring, saving or changing the review queue. Run this node on its own.",
            category=CATEGORY + "/pipeline",
            inputs=[
                io.String.Input("folder", default="photo_finish_examples/shoebox",
                                tooltip="The original scans. Use the folder from Load Photo From Folder."),
                io.String.Input("output_folder", default="photo_finish_examples/shoebox",
                                tooltip="The batch output folder used by Output Names, relative to ComfyUI's output folder."),
            ],
            outputs=[io.String.Output(display_name="report", tooltip="Counts and a line for each scan, in the loader's index order.")],
            is_output_node=True,
        )

    @classmethod
    def fingerprint_inputs(cls, **kwargs):
        return float("nan")  # results can change without edits to this graph

    @classmethod
    def execute(cls, folder, output_folder) -> io.NodeOutput:
        path, names, photo_names = LoadPhotoFromFolder._files(folder, allow_empty=True)
        root = delivery.output_subfolder(output_folder, "Batch Status: output_folder")

        def saved_at(i, damaged):
            return LoadPhotoFromFolder._saved(os.path.join(path, names[i]), photo_names[i], root, damaged)

        report = batch.status_report(names, saved_at)
        return io.NodeOutput(report, ui=_ui(report))


def _preview_ref(image, cls, long_side=2560, size=None):
    img = image[:1, ..., :3]
    h, w = img.shape[1:3]
    tw, th = size or ((w, h) if max(w, h) <= long_side else delivery.fit(w, h, long_side))
    if (tw, th) != (w, h):
        img = comfy.utils.common_upscale(img.movedim(-1, 1), tw, th, "lanczos", "disabled").movedim(1, -1).clamp(0, 1)
    return ui.PreviewImage(img, cls=cls).values[0], (tw, th)


class QAGate(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="PhotoFinishQAGate",
            display_name="QA Gate",
            search_aliases=["approve", "approval", "review", "checkpoint", "pause", "gate", "quality check", "photo finish"],
            description="Stops the run here until you approve what came in. Shows the image (with a slider against the original, if connected), face similarity scores and any text. Approve & continue re-runs the workflow: steps before the gate come from the cache where they can, so mostly what comes after it runs. New seed & run picks a new seed on the node chosen in New seed on: Auto is the nearest seed behind the image (usually its sampler, not a prompt writer wired to text); pick another seeded node there to change its seed instead, or Everything upstream for a whole new take (a new prompt and a new image from it). Approval belongs to the exact image and text, so a new seed or prompt locks the gate again. Load image… replaces what came in with an image you pick (an earlier take, say) and passes it on. Bypass the node to skip QA.",
            category=CATEGORY + "/pipeline",
            inputs=[
                io.Image.Input("image", lazy=True, tooltip="What to check. Passed through once approved. Not computed at all while an image is loaded with Load image…, so what feeds only this input doesn't run again."),
                io.String.Input("approval", default="", socketless=True,   # js/qa_gate.js shows it as the panel
                                tooltip="Approve here: once you approve, the gate passes on what came in. Saved as the approved image's fingerprint."),
                io.Image.Input("original", optional=True, tooltip="The same frame before this step, for the slider and the face check."),
                io.String.Input("text", optional=True, force_input=True, tooltip="Text to check and pass through, e.g. the video prompt."),
                io.Float.Input("auto_approve_faces", default=0.0, min=0.0, max=1.0, step=0.01, advanced=True,
                               tooltip="Pass without asking when every face is judged and scores at least this, and no face is missing, added or too small to judge (needs original). 0 always asks, and so does the review queue."),
                io.Int.Input("min_face", default=96, min=32, max=1024, advanced=True,
                             tooltip="Faces smaller than this (pixels in the original) are counted but not judged."),
                # optional, so API prompts saved before them still validate
                io.Float.Input("ok_above", default=qa.OK_ABOVE, min=0.0, max=1.0, step=0.01, advanced=True, optional=True,
                               tooltip="Face scores at or above this show green (same person). Match Face Identity Check's ok_above if you changed it there. Doesn't change auto_approve_faces."),
                io.Float.Input("check_above", default=qa.CHECK_ABOVE, min=0.0, max=1.0, step=0.01, advanced=True, optional=True,
                               tooltip="Face scores from this up to ok_above show yellow (worth a look); below it, red (likely changed)."),
                io.String.Input("color_only", optional=True, force_input=True, lazy=True,
                                tooltip="Connect Color Only's details for this image to mark reconstructed faces. For a saved review PNG, connect Load Photo From Folder's held_color_only."),
                io.Boolean.Input("hold_reconstructed_faces", default=False, optional=True, advanced=True,
                                 tooltip="Require manual review even for high scores when Color Only replaced a whole face. With this on, automatic approval needs Color Only's details and remove_damage enabled."),
                ReviewType.Input("review", optional=True,
                                  tooltip="Connect Load Photo From Folder's review output in review queue mode. Each saved take needs a manual decision. Save the approved image to the matching _2_after prefix."),
            ],
            outputs=[io.Image.Output(display_name="image"), io.String.Output(display_name="text"),
                     io.Image.Output(display_name="take", tooltip="The incoming image whether approved or not, e.g. to save every take. Skipped while an image is loaded."),
                     io.Boolean.Output(display_name="generated", tooltip="True when the image came from upstream, false when it was loaded. Feed it to Run If to skip upstream-only extras, like a prompt preview, when an image is loaded."),
                     io.Boolean.Output(display_name="held", tooltip="True while the gate holds the image back. In a batch, feed it to Run If with take to save held results for review."),
                     io.String.Output(display_name="qa", tooltip="How the image was approved, as JSON: approved, auto, override or held, each face's score, and why it was held. Connect it to Web Export's details to keep it in the manifest.")],
            hidden=[io.Hidden.unique_id, io.Hidden.extra_pnginfo],
            has_intermediate_output=True,   # re-send the panel's data on cached runs, or it stays empty
        )

    @staticmethod
    def _parse(approval):
        """The widget holds the approved fingerprint, or JSON {"approved", "override", "for"} once an image is loaded;
        "for" is the fingerprint of the original it was loaded for (absent in workflows saved before 0.4.0)."""
        if isinstance(approval, str) and approval.startswith("{"):
            try:
                v = json.loads(approval)
                return str(v.get("approved") or ""), str(v.get("override") or ""), str(v.get("for") or "")
            except json.JSONDecodeError:
                pass
        return approval or "", "", ""

    @classmethod
    def _live(cls, approval, original):
        """(approved, override, set_aside): a loaded image applies only to the photo it was loaded for, so a batch's
        next photo (example 10) can't pass with the previous photo's image under its own name."""
        approved, override, bound = cls._parse(approval)
        if override and not qa.override_applies(bound, None if original is None else delivery.qa_key(original)):
            return approved, "", override
        return approved, override, ""

    @staticmethod
    def _load(name):
        import folder_paths

        path = folder_paths.get_annotated_filepath(name)
        if not path or not os.path.isfile(path):
            raise FileNotFoundError(f"QA Gate: the loaded image {name!r} isn't in the input folder any more; load it again or clear it")
        return batch.read_scan(path)

    @classmethod
    def check_lazy_status(cls, approval, image=None, original=None, **kwargs):
        if kwargs.get("review") is None and cls._live(approval, original)[1]:
            return []
        needed = ["image"] if image is None else []
        if "color_only" in kwargs and kwargs["color_only"] is None:
            needed.append("color_only")
        return needed

    @classmethod
    def fingerprint_inputs(cls, approval, **kwargs):
        approved, override, _ = cls._parse(approval)
        if override:
            import folder_paths
            path = folder_paths.get_annotated_filepath(override)
            return f"{approval}|{os.path.getmtime(path) if path and os.path.isfile(path) else 'missing'}"
        # A held take writes its details into *this prompt's* PNG metadata. A cached
        # gate would let Save Image retry with fresh, empty metadata. Keep upstream
        # work and explicit approvals cacheable.
        return approval if approved else float("nan")

    @classmethod
    def execute(cls, approval, image=None, original=None, text=None, auto_approve_faces=0.0, min_face=96,
                ok_above=qa.OK_ABOVE, check_above=qa.CHECK_ABOVE, color_only=None,
                hold_reconstructed_faces=False, review=None) -> io.NodeOutput:
        from comfy_execution.graph_utils import ExecutionBlocker

        original_key = None
        if original is not None:
            original_key = delivery.saved_image_key(original) if review else delivery.qa_key(original)
        if review:
            # Re-resolve the queue when an action arrives. A newer take, a changed crop or
            # another reviewer's save must never transfer a decision to a different pair.
            key = review.key(delivery.saved_image_key(image), original_key, text)
            action, override = review_queue.decision(approval, key)
            context = {"filename": review.filename, "position": review.position, "total": review.total,
                       "remaining": review.remaining, "reasons": review.reasons, "finished": review.finished}
            turned_down = {"skip": ("skipped", review.defer), "retake": ("retake", review.redo)}
            if review.finished:
                turned_down["keep"] = ("kept", review.keep)
            if action in turned_down:
                state, save = turned_down[action]
                save()
                return io.NodeOutput(*[ExecutionBlocker(None)] * 6, ui={"qa": [{"state": state, "review": context, "key": key}]})
            approval, set_aside = (key if action == "approve" else ""), ""
            auto_approve_faces = 0.0
        else:
            approval, override, set_aside = cls._live(approval, original)
        take = ExecutionBlocker(None) if override else image
        if override:
            image = cls._load(override)
        if image.shape[0] > 1:   # it shows and fingerprints one image, so it mustn't pass others unseen
            raise ValueError(f"QA Gate checks one image at a time and got a batch of {image.shape[0]}. Put Image From Batch "
                             "in front of it to pick one, or load one photo per run with Load Photo From Folder.")
        if not review:
            key = delivery.qa_key(image, text)
        res_ref, (pw, ph) = _preview_ref(image, cls)
        info = {"key": key, "result": res_ref, "original": None, "faces": [], "lowest": None, "text": text or "",
                "override": override, "ok_above": ok_above, "check_above": check_above,
                # js/qa_gate.js binds a loaded image to this original, and clears one the gate set aside
                "original_key": original_key, "override_set_aside": set_aside}
        if review:
            info["review"] = context
        faces, small, lowest, lines = None, 0, 1.0, []
        # A loaded replacement has no connection to the upstream repairs.
        record = None if override else delivery.parse_color_only(color_only)[0]
        boxes = (record or {}).get("reconstructed_faces")
        H, W = image.shape[1:3]
        if original is not None:
            info["original"] = _preview_ref(original, cls, size=(pw, ph))[0]
            device = comfy.model_management.get_torch_device()
            faces, small = faceid.compare(original[0, ..., :3].to(device, torch.float32),
                                          image[0, ..., :3].to(device, torch.float32), min_face)
            lines, lowest = qa.face_summary(faces, small, min_face, ok_above, check_above, auto_approve_faces)
            lines += _shape_note(original, image)
        unscored = faceid.mark_reconstructions(faces or [], boxes, (W, H)) if boxes is not None else []
        info["faces"] = [{"box": [v / s for v, s in zip(f["box"], (W, H, W, H))],
                          "s": f["similarity"], "note": f["note"], "reconstructed": f.get("reconstructed", False),
                          "label": qa.score_text(f["similarity"], ok_above, check_above, auto_approve_faces)} for f in faces or []]
        # A small or unmatched region still needs a zoom button. It must never count as a scored face.
        info["faces"].extend({"box": b, "s": None, "note": "unscored", "reconstructed": True} for b in unscored)
        if boxes:
            ids = [str(i) for i, f in enumerate(info["faces"], 1) if f["reconstructed"]]
            lines.insert(0, f"Color Only reconstructed face{'s' if len(ids) > 1 else ''} {', '.join(ids)}. Select to inspect.")
        elif record and record["faces_taken_whole"]:
            lines.insert(0, "Color Only reconstructed faces, but the details have no locations. Check the photo by eye.")
        elif color_only and not record and not override:
            lines.insert(0, "Couldn't read color_only. Connect Color Only's details for this image.")
        d = qa.gate(key, approval, override, auto_approve_faces, faces, small, lowest, ok_above, check_above,
                    record, hold_reconstructed_faces)
        if not d["approved"] and not review:
            delivery.remember_held_details(getattr(cls.hidden, "extra_pnginfo", None), image, record, d["why"], original)
        if review and original is not None:
            if original_key == review.crop_key:
                lines.insert(0, "The comparison matches the saved batch crop.")
            else:
                lines.insert(0, "No verified crop. Check the alignment before approving.")
        if review and review.unverified:
            lines.insert(0, batch.UNVERIFIED)
        if review and review.warning:
            lines.insert(0, review.warning)
        # sent while held too, like take, so a batch can keep it beside the held result
        details = json.dumps(qa.details(d, faces, small, min_face, auto_approve_faces, ok_above, check_above, override,
                                        (image.shape[2], image.shape[1])), ensure_ascii=False)
        info["state"], info["lowest"] = d["state"], d["lowest"]
        if set_aside:
            name = os.path.basename(set_aside.replace("\\", "/"))
            lines.insert(0, f"Set aside {name}. Could not verify its match to this photo. Load it again if it belongs here.")
        lines = d["head"] + lines
        info["report"] = lines   # shown in the panel (js/qa_gate.js), so no progress text under it
        if d["approved"]:
            return io.NodeOutput(image, text or "", take, not override, False, details, ui={"qa": [info]})
        return io.NodeOutput(ExecutionBlocker(None), ExecutionBlocker(None), take, not override, True, details, ui={"qa": [info]})


class QAVideoGate(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="PhotoFinishQAVideoGate",
            display_name="QA Video Gate",
            search_aliases=["approve video", "video approval", "review video", "gate", "photo finish"],
            description="Stops the run here until you approve the video that came in, e.g. before a paid upscale. Plays the clip with its sound. Approve & continue re-runs the workflow: steps before the gate come from the cache where they can, so mostly what comes after it runs. New seed & run picks a new seed on the node chosen in New seed on: Auto is the nearest seed behind the video (the video sampler's noise seed); pick another seeded node there, such as a prompt writer's, to change its seed instead, or Everything upstream to change them all. Approval belongs to that exact clip, so a new take locks the gate again. Bypass the node to skip QA.",
            category=CATEGORY + "/pipeline",
            inputs=[
                io.Video.Input("video", lazy=True, tooltip="The clip to check. Passed through once approved."),
                io.String.Input("approval", default="", socketless=True,   # js/qa_gate.js shows it as the panel
                                tooltip="Approve here: once you approve, the gate passes on what came in. Saved as the approved clip's fingerprint."),
            ],
            outputs=[io.Video.Output(display_name="video")],
            hidden=[io.Hidden.unique_id],
            has_intermediate_output=True,
        )

    @classmethod
    def check_lazy_status(cls, approval, video=None, **kwargs):
        return [] if video is not None else ["video"]

    @classmethod
    def fingerprint_inputs(cls, approval, **kwargs):
        return approval

    @classmethod
    def execute(cls, approval, video=None) -> io.NodeOutput:
        import hashlib
        import folder_paths
        from comfy_execution.graph_utils import ExecutionBlocker
        from . import streamvideo

        approval = QAGate._parse(approval)[0]             # a stray Load-image JSON from the image gate counts as unapproved
        reader = streamvideo.Reader(video)
        width, height, fps, _ = reader.info()
        sound = reader.audio()
        folder = os.path.join(folder_paths.get_temp_directory(), "photofinish_qa")
        os.makedirs(folder, exist_ok=True)
        # Hash every frame as it passes through the encoder, without retaining the clip.
        h = hashlib.sha256(f"{width}x{height}@{fps}".encode())
        if sound is not None:
            wave = sound["waveform"].float().cpu().contiguous()
            h.update(f"{sound['sample_rate']}:{tuple(wave.shape)}".encode())
            h.update(wave.numpy())
        part = os.path.join(folder, f"_writing_{os.getpid()}.mp4")
        writer = None
        try:
            writer = streamvideo.Writer(part, *streamvideo.even_size(width, height), fps,
                                        crf=20, preset="veryfast", audio=sound)
            for frames in reader.frames(batch=16):
                for frame in frames:
                    h.update(delivery.saved_image_key(frame[None]).encode("ascii"))
                writer.write(streamvideo.pad_even(frames))
            writer.close()
            i = writer.frames
            key = h.hexdigest()[:16]
            name = f"{key}.mp4"
            preview = os.path.join(folder, name)
            try:
                os.replace(part, preview)
            except PermissionError:
                # Windows can keep the content-addressed preview open during playback.
                if os.name != "nt" or not os.path.isfile(preview) or not os.path.getsize(preview):
                    raise
                os.unlink(part)
        except BaseException:
            if writer is not None:
                with suppress(Exception):
                    writer.out.close()
            with suppress(OSError):
                os.unlink(part)
            raise
        state = "approved" if approval == key else "waiting"
        lines = [{"approved": "approved", "waiting": "waiting for approval: everything after this node is on hold"}[state],
                 f"{width} x {height}, {i} frames, {i / fps:.2f} s at {fps:g} fps, {'with' if sound is not None else 'no'} sound"]
        info = {"key": key, "video": {"filename": name, "subfolder": "photofinish_qa", "type": "temp"},
                "state": state, "report": lines, "faces": [], "text": "", "override": ""}
        return io.NodeOutput(video if state == "approved" else ExecutionBlocker(None), ui={"qa": [info]})


class WebExport(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="PhotoFinishWebExport",
            display_name="Web Export",
            search_aliases=["web", "export", "avif", "webp", "manifest", "publish", "delivery", "photo finish"],
            description="Writes web-ready files, replacing matching filenames and leaving other files in place: before and after resized to the same pixel size so they crossfade exactly, the video as H.264 MP4 that starts playing while it downloads, a poster image from the video's first frame, and <name>.json listing it all.",
            category=CATEGORY + "/pipeline",
            inputs=[
                io.Image.Input("before", tooltip="The old photo, straightened and cropped."),
                io.Image.Input("after", tooltip="The finished photo."),
                io.String.Input("prefix", default="photo_finish/web/photo", tooltip="Folder and name inside the output folder; connect Output Names' web output."),
                io.Video.Input("video", optional=True, tooltip="The clip. Leave unconnected for photos only."),
                io.String.Input("caption", default="", multiline=True, tooltip="Optional text for the page, e.g. \"Maurice and Jeanne, Lyon, 1952\". Saved in the manifest."),
                io.Int.Input("long_side", default=2048, min=512, max=8192, step=64,
                             tooltip="Long side of before and after, in pixels. Never larger than the after image."),
                io.Combo.Input("image_format", options=["avif", "webp", "jpeg"], default="avif",
                               tooltip="avif is smallest and works in every current browser. webp or jpeg for older ones."),
                io.Int.Input("quality", default=80, min=30, max=100, advanced=True,
                             tooltip="Image quality. avif looks clean from about 70, webp and jpeg from about 85."),
                io.Int.Input("video_long_side", default=1920, min=0, max=8192, step=16,
                             tooltip="Long side of the web video in pixels; larger clips are scaled down. 1920 gives 1080 x 1920 for 9:16, which phones and laptops show sharp. 0 keeps the clip's size. Clips with odd dimensions repeat the last row or column for H.264."),
                io.Int.Input("video_crf", default=24, min=12, max=35, advanced=True,
                             tooltip="H.264 quality: lower is better and bigger. 24 is about 5 MB for 8 s at 1080p and looks the same as the original; 20 doubles the size."),
                # optional, so API prompts saved before it still validate
                io.String.Input("details", optional=True, force_input=True,
                                tooltip="QA Gate's qa output: how the photo was approved and its face scores, saved in the manifest under qa."),
                io.String.Input("color_only", optional=True, force_input=True,
                                tooltip="Color Only's details output: how much of the photo was repaired from the colorized image and how many faces were taken whole from it, saved in the manifest under color_only. When a switch picks between Color Only and the colorized image, as in the examples, pass this through a second switch on the same boolean, so the manifest describes Color Only only when its result is the one exported. Left out when details says QA Gate passed on an image loaded with Load image…, which replaces Color Only's result when the gate comes after it."),
            ],
            outputs=[io.String.Output(display_name="manifest", tooltip="The path of <name>.json, which lists the files."),
                     io.String.Output(display_name="report", tooltip="Where the files went, their sizes and how many."),
                     io.Boolean.Output(display_name="exported", tooltip="True after all files and the manifest are written. Connect to Run If to wait for the export before saving the finished photo.")],
            hidden=[io.Hidden.unique_id],
            is_output_node=True,
        )

    @classmethod
    def execute(cls, before, after, prefix, video=None, caption="", long_side=2048, image_format="avif",
                quality=80, video_long_side=1920, video_crf=24, details=None, color_only=None) -> io.NodeOutput:
        import folder_paths

        checks, details_note = delivery.parse_details(details)
        found, color_only_note = delivery.parse_color_only(color_only, checks)
        folder, stem = delivery.resolve(folder_paths.get_output_directory(), prefix)
        os.makedirs(folder, exist_ok=True)
        with delivery.export_stage(folder) as stage:
            ext = {"avif": "avif", "webp": "webp", "jpeg": "jpg"}[image_format]
            bh, bw = before.shape[1:3]
            ah, aw = after.shape[1:3]
            w, h = delivery.fit(bw, bh, min(long_side, max(aw, ah)), even=False)
            files = {}
            for name, img in (("before", before), ("after", after)):
                files[name] = f"{stem}_{name}.{ext}"
                delivery.save_still(delivery.to_pil(img).resize((w, h), Image.LANCZOS), os.path.join(stage, files[name]),
                                    image_format, quality)
            manifest = {"schema": delivery.MANIFEST_SCHEMA, "id": stem, "caption": caption.strip(), "width": w, "height": h,
                        "before": files["before"], "after": files["after"], "video": None}
            rel = os.path.relpath(folder, folder_paths.get_output_directory()).replace(os.sep, "/")
            lines = ["output/" + ("" if rel == "." else rel + "/"),
                     f"before + after: {w} x {h} {image_format}"]
            if before.shape[0] > 1 or after.shape[0] > 1:
                lines.append("batch: only the first image was used")
            if abs(bw / bh - aw / ah) / (aw / ah) > 0.03:
                lines.append(f"after ({aw}x{ah}) isn't the shape of before ({bw}x{bh}): it was resized to before's "
                             "proportions, so connect the same crop to both")
            if video is not None:
                from . import streamvideo

                reader = streamvideo.Reader(video)
                vw, vh, fps, count = reader.info()
                sound = reader.audio()
                vfile, pfile = f"{stem}_video.mp4", f"{stem}_poster.{ext}"
                vpath = os.path.join(stage, vfile)
                scale = video_long_side and max(vw, vh) > video_long_side
                resample = sound is not None and streamvideo.aac_rate(sound["sample_rate"]) != sound["sample_rate"]
                # Count unknown-length files during encoding. Host save_to can crop odd dimensions.
                if scale or reader.components is not None or vw % 2 or vh % 2 or not count or resample:
                    tw, th = delivery.fit(vw, vh, video_long_side) if scale else streamvideo.even_size(vw, vh)
                    writer = streamvideo.Writer(vpath, tw, th, fps, crf=video_crf, preset="medium", audio=sound)
                    poster = None
                    try:
                        for frames in reader.frames(batch=16):
                            if scale:
                                scaled = comfy.utils.common_upscale(frames.movedim(-1, 1), tw, th, "area", "disabled")
                                frames = scaled.movedim(1, -1).clamp(0, 1)
                            else:
                                frames = streamvideo.pad_even(frames)
                            if poster is None:
                                poster = frames[:1].clone()
                            writer.write(frames)
                        writer.close()
                    except BaseException:
                        with suppress(Exception):
                            writer.out.close()  # release the staged MP4 before cleanup on Windows
                        raise
                    if (tw, th) != (vw, vh):
                        action = "scaled" if scale else "padded"
                        lines.append(f"video {action} from {vw} x {vh}")
                    vw, vh, count = tw, th, writer.frames
                else:
                    video.save_to(vpath, format="mp4", codec="h264", crf=float(video_crf), chroma_subsampling="420", bit_depth=8)
                    poster = next(reader.frames(batch=1))
                delivery.save_still(delivery.to_pil(poster), os.path.join(stage, pfile), image_format, quality)
                files["video"], files["poster"] = vfile, pfile
                manifest["video"] = {"src": vfile, "poster": pfile, "width": vw, "height": vh,
                                     "duration": round(count / fps, 3), "fps": fps, "audio": sound is not None}
                mb = os.path.getsize(vpath) / 1e6
                lines.append(f"video: {vw} x {vh}, {manifest['video']['duration']:.2f} s, {mb:.1f} MB H.264")
            if checks is not None:
                manifest["qa"] = checks
                lines.append(f"qa: {checks['state']} saved in the manifest")
            elif details_note:
                lines.append(details_note)
            if found is not None:
                manifest["color_only"] = found
                lines.append("color_only: Color Only's details saved in the manifest")
            elif color_only_note:
                lines.append(color_only_note)
            manifest_name = f"{stem}.json"
            delivery.write_manifest(os.path.join(stage, manifest_name), manifest)
            written = list(files.values()) + [manifest_name]
            sizes = delivery.publish_export(stage, folder, written) / 1e6
        path = os.path.join(folder, manifest_name)
        lines.append(f"{len(written)} files written, {sizes:.1f} MB in total")
        rep_text = _report(cls, lines)
        return io.NodeOutput(path, rep_text, True, ui=_ui(rep_text))


class ReuseRestoration(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="PhotoFinishReuseRestoration",
            display_name="Reuse Restoration",
            search_aliases=["cache", "save restoration", "reuse", "skip sampler", "fibo result", "photo finish"],
            description="Saves the restore model's result, and uses the saved one the next time it would come out the same. If the photo, the known facts and every setting before this node are unchanged, seed included, the restore model and its prompt writer don't run at all, even after a restart. So you can change the finish of a whole batch in seconds per photo.",
            category=CATEGORY + "/pipeline",
            inputs=[
                io.Image.Input("restored", lazy=True, tooltip="The restore model's result, e.g. from VAE Decode. Not computed when a saved one matches."),
                io.Image.Input("original", tooltip="The photo that goes into the restore model, e.g. the cropped scan. A different photo or crop needs a new restoration."),
                io.String.Input("filename_prefix", default="photo_finish/work/photo_fibo",
                                tooltip="Where to save, inside ComfyUI's output folder, and where to look for saved results. Connect Output Names' fibo output."),
                io.Boolean.Input("reuse", default=True,
                                 tooltip="Off: always run the restore model. Use it after replacing a model file with another of the same name, which this node can't notice."),
                io.String.Input("known_facts", optional=True, force_input=True,
                                tooltip="In a batch, connect Load Photo From Folder's notes, so that a change in a photo's text file makes a new restoration."),
            ],
            outputs=[io.Image.Output(display_name="image", tooltip="The restoration as saved, in 8-bit color. The same whether it's new or reused."),
                     io.Boolean.Output(display_name="is_new", tooltip="True when the restore model ran, false when the saved result was used. Feed it to Run If to skip extras such as a prompt preview."),
                     io.String.Output(display_name="report")],
            hidden=[io.Hidden.unique_id, io.Hidden.prompt, io.Hidden.extra_pnginfo],
            is_output_node=True,
        )

    @classmethod
    def _look(cls, original, filename_prefix, reuse, known_facts):
        """(fingerprints for this run, the saved picture that has them, why there's none). The fingerprints are None if
        they can't be told."""
        import folder_paths

        folder, stem, *_ = folder_paths.get_save_image_path(filename_prefix, folder_paths.get_output_directory())
        try:
            wanted = restorations.record(delivery.saved_image_key(original),
                                         restorations.recipe(cls.hidden.prompt, str(cls.hidden.unique_id), known_facts or ""))
        except ValueError as error:
            return None, None, f"To reuse it later, {error}."
        if not reuse:
            return wanted, None, "Didn't look for a saved one: reuse is off."
        names = restorations.saves(folder, stem)
        for name in names:
            path = os.path.join(folder, name)
            if restorations.made_with(path) == wanted and delivery.readable_result(path):
                return wanted, path, ""
        return wanted, None, "No saved result has the same photo, known facts, settings and seed." if names else ""

    @classmethod
    def check_lazy_status(cls, original, filename_prefix, reuse=True, known_facts=None, restored=None):
        if restored is not None:
            return []
        return [] if cls._look(original, filename_prefix, reuse, known_facts)[1] else ["restored"]

    @classmethod
    def execute(cls, original, filename_prefix, reuse=True, known_facts=None, restored=None) -> io.NodeOutput:
        import folder_paths

        wanted, path, why = cls._look(original, filename_prefix, reuse, known_facts)
        if path:
            rep_text = _report(cls, [f"Reused {os.path.basename(path)}. The restore model didn't run."])
            return io.NodeOutput(batch.read_scan(path), False, rep_text, ui=_ui(rep_text))
        if restored is None:
            raise ValueError("Reuse Restoration: the saved result was removed during this run. Run it again.")
        if restored.shape[0] > 1:
            raise ValueError(f"Reuse Restoration saves one image at a time and got a batch of {restored.shape[0]}.")
        folder, stem, counter, *_ = folder_paths.get_save_image_path(filename_prefix, folder_paths.get_output_directory())
        name = f"{stem}_{counter:05}_.png"
        path = os.path.join(folder, name)
        delivery.to_pil(restored).save(path, pnginfo=_png_metadata(cls, wanted), compress_level=4)
        rep_text = _report(cls, [f"Saved {name}.", *[why] * bool(why)])
        return io.NodeOutput(batch.read_scan(path), True, rep_text, ui=_ui(rep_text))


def _png_metadata(cls, made_with):
    """What Save Image writes, so the PNG still opens its workflow, plus the fingerprints to find it by."""
    from comfy.cli_args import args

    metadata = PngInfo()
    if made_with:
        metadata.add_text(restorations.RECORD, json.dumps(made_with))
    if not args.disable_metadata:
        for key, value in {"prompt": cls.hidden.prompt, **(cls.hidden.extra_pnginfo or {})}.items():
            metadata.add_text(key, json.dumps(value))
    return metadata


class RunIf(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        template = io.MatchType.Template("value")
        return io.Schema(
            node_id="PhotoFinishRunIf",
            display_name="Run If",
            search_aliases=["if", "enable", "toggle", "optional", "skip", "gate", "photo finish"],
            description="Passes value on when condition is on. When it's off, nothing upstream of value runs and every node that uses the output is skipped quietly, save nodes included. Use it to switch a whole branch, like the video upscale, on and off.",
            category=CATEGORY + "/pipeline",
            inputs=[
                io.Boolean.Input("condition", default=True,
                                 tooltip="On: value passes through. Off: value's branch doesn't run, and nodes using the output are skipped."),
                io.MatchType.Input("value", template=template, lazy=True,
                                   tooltip="Anything: an image, text, a video. Only computed when condition is on."),
            ],
            outputs=[io.MatchType.Output(template=template, display_name="value")],
        )

    @classmethod
    def check_lazy_status(cls, condition, value=None):
        return ["value"] if condition and value is None else []

    @classmethod
    def execute(cls, condition, value=None) -> io.NodeOutput:
        from comfy_execution.graph_utils import ExecutionBlocker
        return io.NodeOutput(value if condition else ExecutionBlocker(None))


NODES = [OutputNames, LoadPhotoFromFolder, BatchStatus, QAGate, QAVideoGate, WebExport, ReuseRestoration, RunIf]
