"""The one server route of this pack, for the Queue folder button (js/queue_folder.js). It reads and never writes."""
import asyncio

from aiohttp import web
from server import PromptServer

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


def add():
    server = getattr(PromptServer, "instance", None)  # none when a tool loads the nodes without starting ComfyUI
    if server:
        server.routes.get("/photo_finish/runs_needed")(runs_needed)
