"""CI compares the settings saved in the examples with the nodes they load (.github/comfyui-compat/check_backend.py)."""
import importlib.util

from conftest import ROOT

_spec = importlib.util.spec_from_file_location("check_backend", ROOT / ".github/comfyui-compat/check_backend.py")
check_backend = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_backend)

INFO = {"Sampler": {"input": {
    "required": {"model": ["MODEL", {}], "preset": ["COMBO", {"options": ["Hi-res pass: Euler, 12 steps", "Draft"]}],
                 "scheduler": [["simple", "beta"], {}], "steps": ["INT", {"min": 0, "max": 200}], "seed": ["INT"]},
    "optional": {"lora": ["COMBO", {"options": ["none"]}], "remote": ["COMBO", {}], "refs": ["COMFY_AUTOGROW_V3", {}]}}}}


def stale(links=(), node_type="Sampler", **settings):
    node = {"id": 35, "type": node_type, "widgets_values_named": settings, "inputs": [{"name": n, "link": 1} for n in links]}
    return check_backend.stale_settings({"nodes": [node]}, INFO)


def test_settings_the_node_still_takes():
    assert not stale(preset="Draft", scheduler="beta", steps=200, seed=2**64 - 1, lora="turbo_768p.safetensors",
                     remote="anything", control_after_generate="fixed", links=("model", "preset", "refs.ref_0"))
    assert not stale(node_type="FromAnotherPack", preset="gone")
    assert not check_backend.stale_settings({"nodes": [{"id": 1, "type": "Sampler"}]}, INFO)


def test_settings_the_node_dropped():
    (renamed,) = stale(preset="Hi-res pass: Euler, 12 steps, denoise 0.3")
    assert "Sampler (node 35): preset is 'Hi-res pass: Euler, 12 steps, denoise 0.3'" in renamed
    assert len(stale(scheduler="karras", steps=201, links=("model", "old_input"))) == 3


def test_settings_inside_a_subgraph():
    node = {"id": 2, "type": "Sampler", "widgets_values_named": {"preset": "gone"}}
    assert check_backend.stale_settings({"nodes": [], "definitions": {"subgraphs": [{"nodes": [node]}]}}, INFO)
