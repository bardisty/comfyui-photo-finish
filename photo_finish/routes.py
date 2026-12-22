"""This pack's server routes, for the Queue folder button (js/queue_folder.js) and the corner editor
(js/corner_pin.js). They read and never write."""
import asyncio

from aiohttp import web
from server import PromptServer

from . import perspective
from .pipeline import LoadPhotoFromFolder


def already_queued(batch):
    """The photos of this folder that the button has waiting or running. js/qa_gate.js marks its runs."""
    running, pending = PromptServer.instance.prompt_queue.get_current_queue_volatile()
    nodes = [node for item in [*running, *pending] for node in item[2].values()]
    return {node["inputs"].get("index") for node in nodes if (node.get("_meta") or {}).get("photo_finish_folder") == batch}


async def runs_needed(request):
    """Which photos of a folder need a run. The folders are the ones a queued loader could read anyway."""
    batch = {key: request.query.get(key, "") for key in ("folder", "only", "output_folder")}
    try:
        start = max(0, int(request.query.get("start", "0")))
        queued = already_queued(batch)  # before the check, or a photo that finishes meanwhile would run again
        # opening a folder of scans takes a while, so the server keeps answering meanwhile
        found = await asyncio.to_thread(LoadPhotoFromFolder.runs_needed, *batch.values(), start)
    except (OSError, ValueError) as error:  # no such folder, or one Output Names refuses too
        return web.json_response({"error": str(error)}, status=400)
    found["queued"] = len(queued.intersection(found["runs"]))
    for key in ("runs", "retakes"):
        found[key] = [i for i in found[key] if i not in queued]
    return web.json_response(found)


def _find_corners(name, mode):
    import nodes

    # Load Image itself, so the pixels are the run's, and it refuses a path outside ComfyUI's own folders. On the CPU,
    # which leaves a running job its GPU memory: the corners come out the same.
    image = nodes.LoadImage().load_image(name)[0][0].cpu()
    found = perspective.find_print(image, inside_mount=mode == "auto: photo inside mount")
    return {**found, "size": [image.shape[1], image.shape[0]]}


async def find_corners(request):
    """Where an auto mode will crop the photo in Load Image, for the editor to show before a run."""
    name, mode = request.query.get("image", ""), request.query.get("mode", "")
    if not name or mode not in perspective.CORNERS_MODES[1:]:
        return web.json_response({"error": "name an image and an auto mode"}, status=400)
    try:
        return web.json_response(await asyncio.to_thread(_find_corners, name, mode))
    except (OSError, ValueError):  # gone, outside the folders, or not a picture
        return web.json_response({"error": "couldn't open the image"}, status=400)


def add():
    server = getattr(PromptServer, "instance", None)  # none when a tool loads the nodes without starting ComfyUI
    if server:
        server.routes.get("/photo_finish/runs_needed")(runs_needed)
        server.routes.get("/photo_finish/find_corners")(find_corners)
