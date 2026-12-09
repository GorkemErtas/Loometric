"""Reviewed Linux envelope for unchanged, independently pinned Windows artifacts."""

import hashlib
import json
import os
import platform
from importlib.resources import files
from pathlib import Path


def policy() -> dict:
    return json.loads(files("loometric.runtime").joinpath("linux_compatibility.json").read_bytes())


def runtime_identity(environment: dict) -> dict:
    release = platform.freedesktop_os_release()
    return {
        "python": environment["python"],
        "dependencies": environment["dependencies"],
        "loometric": environment["loometric"],
        "system": platform.system(),
        "machine": platform.machine(),
        "libc": list(platform.libc_ver()),
        "distribution": {key: release[key] for key in ("ID", "VERSION_ID")},
    }


def compatible_environment(source: dict, current: dict, manifest_sha256: str) -> bool:
    if source == current:
        return True  # Original exact-environment contract, including private test fixtures.
    try:
        approved = policy()
        manifests = {
            digest for name, digest in approved["files"].items() if name.endswith("/manifest.json")
        }
        return (
            approved["schema_version"] == 1
            and approved["promotion_decision"] == "NO_ML_PROMOTION"
            and manifest_sha256 in manifests
            and source == approved["source_environment"]
            and runtime_identity(current) == approved["runtime"]
        )
    except (OSError, ValueError, KeyError, TypeError):
        return False


def verify_inventory(root: Path, *, profile: str | None = None) -> None:
    """Cheap startup readiness check: closed file sets and digests, no ML imports or pickle."""
    approved = policy()
    inventory = approved["files"]
    profile = profile or os.environ.get("LOOMETRIC_MODEL_PROFILE", "full")
    if profile not in ("full", "serving"):
        raise ValueError("REVIEWED_MODEL_PROFILE_REQUIRED")
    if profile == "serving":
        inventory = {
            name: digest
            for name, digest in inventory.items()
            if "/v1/" not in name or name.endswith(("/manifest.json", "/metadata.json"))
        }
    for version in ("v1", "v2", "v3"):
        directory = root / "data/processed/experimental_ml" / version
        expected = {Path(name).name for name in inventory if f"/{version}/" in name}
        if directory.is_symlink() or {p.name for p in directory.iterdir()} != expected:
            raise ValueError("TRUSTED_ARTIFACT_INVENTORY_REQUIRED")
    for name, digest in inventory.items():
        path = root / name
        if path.resolve() != root.resolve() / name or path.stat().st_size > 64 * 1024**2:
            raise ValueError("TRUSTED_ARTIFACT_INVENTORY_REQUIRED")
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError("TRUSTED_ARTIFACT_INVENTORY_REQUIRED")
