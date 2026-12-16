import json

import pytest
from PIL import Image

from autonomous_ia.manifest import read_manifest, verify_manifest, write_manifest


def _manifest(tmp_path):
    figures = tmp_path / "figures"
    figures.mkdir()
    Image.new("RGB", (100, 100), (200, 200, 200)).save(figures / "a.png")
    from autonomous_ia.verifier import sha256

    data = {
        "version": 1,
        "title": "TP",
        "started_at": "2026-12-04T10:00:00Z",
        "duration_s": 12.5,
        "actions": [{"kind": "capture", "value": "a"}],
        "figures": [{"figure": "a", "verdict": "pass",
                     "sha256": sha256(figures / "a.png")}],
    }
    return write_manifest(tmp_path / "run.json", data)


def test_manifest_round_trip(tmp_path):
    path = _manifest(tmp_path)
    data = read_manifest(path)
    assert data["title"] == "TP"
    assert data["duration_s"] == 12.5


def test_manifest_verify_is_clean(tmp_path):
    path = _manifest(tmp_path)
    assert verify_manifest(path) == []


def test_manifest_detects_a_changed_figure(tmp_path):
    path = _manifest(tmp_path)
    Image.new("RGB", (100, 100), (10, 10, 10)).save(tmp_path / "figures" / "a.png")
    problems = verify_manifest(path)
    assert any("changed" in problem for problem in problems)


def test_manifest_detects_a_missing_figure(tmp_path):
    path = _manifest(tmp_path)
    (tmp_path / "figures" / "a.png").unlink()
    assert any("missing" in problem for problem in verify_manifest(path))


def test_manifest_rejects_a_bad_root(tmp_path):
    path = tmp_path / "run.json"
    path.write_text("[]", encoding="utf-8")
    with pytest.raises(TypeError, match="root"):
        read_manifest(path)


def test_manifest_requires_the_core_keys(tmp_path):
    data = {"version": 1, "title": "TP"}
    path = write_manifest(tmp_path / "run.json", data)
    with pytest.raises(ValueError, match="missing"):
        read_manifest(path)


def test_manifest_flags_an_action_without_a_kind(tmp_path):
    path = _manifest(tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["actions"] = [{"value": "a"}]
    path.write_text(json.dumps(data), encoding="utf-8")
    assert any("no kind" in problem for problem in verify_manifest(path))
