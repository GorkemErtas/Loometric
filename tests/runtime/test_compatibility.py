"""The Linux exception is pinned to original bytes and a narrow tested runtime."""

import copy
import hashlib
import sys
from pathlib import Path

import pytest

from loometric.runtime import compatibility as c
from loometric.runtime.verify import assert_parity


def test_original_exact_environment_still_works():
    assert c.compatible_environment({"private": "fixture"}, {"private": "fixture"}, "private")


@pytest.fixture
def linux(monkeypatch):
    approved = c.policy()
    source = approved["source_environment"]
    current = {**source, "platform": "Linux-kernel-varies-between-hosts"}
    monkeypatch.setattr(
        c,
        "runtime_identity",
        lambda env: {
            **approved["runtime"],
            **{k: env[k] for k in ("python", "dependencies", "loometric")},
        },
    )
    manifest = next(v for k, v in approved["files"].items() if k.endswith("/manifest.json"))
    return source, current, manifest, approved


def test_only_pinned_source_manifests_accept_linux(linux):
    source, current, manifest, _ = linux
    assert c.compatible_environment(source, current, manifest)
    assert not c.compatible_environment(source, current, "0" * 64)
    assert not c.compatible_environment({**source, "platform": "unreviewed"}, current, manifest)


@pytest.mark.parametrize("key", ["python", "loometric", "dependencies"])
def test_changed_runtime_version_fails_closed(linux, key):
    source, current, manifest, _ = linux
    assert not c.compatible_environment(source, {**current, key: "changed"}, manifest)


@pytest.mark.parametrize("key", ["machine", "libc", "distribution", "system"])
def test_changed_linux_platform_fails_closed(linux, monkeypatch, key):
    source, current, manifest, approved = linux
    monkeypatch.setattr(c, "runtime_identity", lambda env: {**approved["runtime"], key: "changed"})
    assert not c.compatible_environment(source, current, manifest)


def test_inventory_is_closed_and_hash_checked_before_executable_loading(tmp_path, monkeypatch):
    inventory = {}
    for version in ("v1", "v2", "v3"):
        directory = tmp_path / "data/processed/experimental_ml" / version
        directory.mkdir(parents=True)
        path = directory / "model.joblib"
        path.write_bytes(b"not executable")
        inventory[path.relative_to(tmp_path).as_posix()] = hashlib.sha256(
            path.read_bytes()
        ).hexdigest()
    monkeypatch.setattr(c, "policy", lambda: {"files": inventory})
    c.verify_inventory(tmp_path)
    path.write_bytes(b"tampered")
    with pytest.raises(ValueError):
        c.verify_inventory(tmp_path)
    path.write_bytes(b"not executable")
    extra = directory / "extra"
    extra.touch()
    with pytest.raises(ValueError):
        c.verify_inventory(tmp_path)
    extra.unlink()
    path.unlink()
    with pytest.raises(ValueError):
        c.verify_inventory(tmp_path)


def test_inventory_module_does_not_import_ml():
    # Check the module source rather than this test process (other tests import sklearn).
    source = c.__file__
    assert "import sklearn" not in Path(source).read_text(encoding="utf-8")


def test_serving_projection_preserves_required_hashes_without_legacy_binaries(
    tmp_path, monkeypatch
):
    names = [
        "v1/manifest.json",
        "v1/metadata.json",
        "v1/random_forest.joblib",
        "v1/histogram_gradient_boosting.joblib",
        "v1/grouped_mean.json",
        "v2/model.joblib",
        "v3/model.joblib",
    ]
    inventory = {
        f"data/processed/experimental_ml/{name}": hashlib.sha256(b"verified").hexdigest()
        for name in names
    }
    monkeypatch.setattr(c, "policy", lambda: {"files": inventory})
    for name in inventory:
        if name.endswith(
            ("random_forest.joblib", "histogram_gradient_boosting.joblib", "grouped_mean.json")
        ):
            continue
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"verified")
    c.verify_inventory(tmp_path, profile="serving")
    with pytest.raises(ValueError):
        c.verify_inventory(tmp_path, profile="full")
    with pytest.raises(ValueError):
        c.verify_inventory(tmp_path, profile="unknown")
    (tmp_path / "data/processed/experimental_ml/v1/metadata.json").write_bytes(b"tampered")
    with pytest.raises(ValueError):
        c.verify_inventory(tmp_path, profile="serving")


def test_parity_compares_statuses_abstentions_and_full_structure():
    report = {"results": [{"prediction": 0.5, "support": "REVIEW", "other": None}], "flag": False}
    close = copy.deepcopy(report)
    close["results"][0]["prediction"] += 1e-13
    assert 0 < assert_parity(close, report) < 1e-12
    for broken in (None, {**report, "flag": 0}, {**report, "extra": 1}):
        with pytest.raises(ValueError):
            assert_parity(broken, report)
    for value in (float("nan"), float("inf"), True, 0.6):
        with pytest.raises(ValueError):
            assert_parity(value, 0.5)


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux target identity")
def test_actual_linux_runtime_matches_reviewed_envelope():
    from loometric.synthetic_training.artifacts import environment

    assert c.runtime_identity(environment()) == c.policy()["runtime"]
