"""The FaceNet weights are in torch's pre-1.6 format, which torch 2.16 won't open with weights_only=True.
faceid reads them with its own unpickler; these check it matches torch and refuses anything but tensors."""
import collections
import os
import pickle

import pytest
import torch

from photo_finish import faceid


def legacy_save(obj, path):
    torch.save(obj, path, _use_new_zipfile_serialization=False)


def test_reads_what_torch_saved(tmp_path):
    torch.manual_seed(0)
    shared = torch.randn(6, 5)
    state = collections.OrderedDict([
        ("conv.weight", torch.randn(4, 3, 3, 3)),
        ("bn.num_batches_tracked", torch.tensor(7)),  # 0-dim int64, as BatchNorm saves it
        ("t.weight", shared.t()),                      # non-contiguous view
        ("rows", shared[2:4]),                         # same storage, nonzero offset
        ("half", torch.randn(3).half()),
        ("empty", torch.zeros(0)),
    ])
    path = tmp_path / "legacy.pt"
    legacy_save(state, path)

    loaded = faceid.load_legacy_state_dict(path)
    assert list(loaded) == list(state)
    for k, v in state.items():
        assert loaded[k].dtype == v.dtype and loaded[k].shape == v.shape and loaded[k].stride() == v.stride(), k
        assert torch.equal(loaded[k], v), k


class RunsCode:
    def __reduce__(self):
        return (os.getcwd, ())


def test_refuses_any_global_but_tensors(tmp_path):
    path = tmp_path / "evil.pt"
    with open(path, "wb") as f:
        for header in (0x1950A86A20F9469CFC6C, 1001, {"protocol_version": 1001, "little_endian": True}):
            pickle.dump(header, f, protocol=2)
        pickle.dump(collections.OrderedDict(w=RunsCode()), f, protocol=2)
        pickle.dump([], f, protocol=2)
    with pytest.raises(pickle.UnpicklingError, match="isn't allowed"):
        faceid.load_legacy_state_dict(path)


def test_refuses_a_zipfile_checkpoint(tmp_path):
    path = tmp_path / "new.pt"
    torch.save({"w": torch.zeros(2)}, path)
    with pytest.raises(pickle.UnpicklingError):  # pickle reads the zip's "PK" as a persistent id
        faceid.load_legacy_state_dict(path)


def test_refuses_a_truncated_file(tmp_path):
    path = tmp_path / "cut.pt"
    legacy_save(collections.OrderedDict(w=torch.randn(100)), path)
    path.write_bytes(path.read_bytes()[:-40])
    with pytest.raises(RuntimeError, match="truncated"):
        faceid.load_legacy_state_dict(path)
