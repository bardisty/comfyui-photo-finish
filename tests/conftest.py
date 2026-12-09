import sys
import types
from pathlib import Path

from hypothesis import settings

ROOT = Path(__file__).resolve().parents[1]

# photo_finish/__init__.py needs ComfyUI, the pure modules under test don't: an empty package lets them import
_pkg = types.ModuleType("photo_finish")
_pkg.__path__ = [str(ROOT / "photo_finish")]
sys.modules.setdefault("photo_finish", _pkg)

# torch's first call in a process is slow, which Hypothesis would report as a flaky deadline
settings.register_profile("default", deadline=None)
settings.register_profile("thorough", deadline=None, max_examples=2000)
settings.load_profile("default")
