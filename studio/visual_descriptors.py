"""Explainable visual descriptors for Shot/reference consistency review.

The built-in descriptor is a lightweight color-layout heuristic, not a semantic
vision model. Providers can be replaced with a validated embedding implementation.
"""
from __future__ import annotations

import hashlib
import math
from pathlib import Path
from typing import Protocol

from .shot_references import get_shot_references

MAX_IMAGE_BYTES = 100 * 1024 * 1024
MAX_IMAGE_PIXELS = 100_000_000
DEFAULT_THRESHOLD = 0.22
DEFAULT_MAX_FRAMES = 500


class VisualDescriptorError(ValueError):
    pass


class VisualDescriptorProvider(Protocol):
    name: str
    version: str

    def describe(self, image_path: Path) -> list[float]:
        """Return a stable, finite numeric feature vector."""
        ...

    def distance(self, left: list[float], right: list[float]) -> float:
        """Return a normalized distance from 0 (same) to 1 (maximally different)."""
        ...


class ColorLayoutDescriptor:
    """4x4 RGB layout plus per-channel 8-bin histograms."""

    name = "builtin-color-layout"
    version = "1"

    def health_check(self):
        return {
            "provider": self.name,
            "version": self.version,
            "network_tested": False,
            "note": "Local color-layout descriptor; no network request is made.",
        }

    def describe(self, image_path: Path) -> list[float]:
        try:
            from PIL import Image
        except ImportError as exc:
            raise VisualDescriptorError(
                "Pillow is required; install ai-animation-studio[images]"
            ) from exc
        try:
            with Image.open(str(image_path)) as source:
                if source.width <= 0 or source.height <= 0:
                    raise VisualDescriptorError("Image dimensions are invalid")
                if source.width * source.height > MAX_IMAGE_PIXELS:
                    raise VisualDescriptorError("Image exceeds the 100 MP decode limit")
                image = source.convert("RGB")
                image.thumbnail((256, 256))
                resampling = getattr(Image, "Resampling", Image).BILINEAR
                grid = image.resize((4, 4), resampling)
                tile_rgb = [value / 255.0 for value in grid.tobytes()]
                raw_pixels = image.tobytes()
                histogram = []
                total = float(max(1, image.width * image.height))
                for channel in range(3):
                    counts = [0] * 8
                    for offset in range(channel, len(raw_pixels), 3):
                        counts[min(7, raw_pixels[offset] // 32)] += 1
                    histogram.extend(count / total for count in counts)
                return tile_rgb + histogram
        except VisualDescriptorError:
            raise
        except Exception as exc:
            raise VisualDescriptorError("Unable to decode image for visual descriptor") from exc

    def distance(self, left, right):
        if len(left) != len(right):
            raise VisualDescriptorError("Reference and frame descriptor dimensions differ")
        return sum(abs(a - b) for a, b in zip(left, right)) / float(len(left))


def _safe_image_path(path_value, root=None):
    unresolved = Path(path_value)
    if unresolved.is_symlink():
        raise VisualDescriptorError("Symbolic-link images are not accepted")
    try:
        path = unresolved.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise VisualDescriptorError("Image path is missing or inaccessible") from exc
    if not path.is_file():
        raise VisualDescriptorError("Image path must be a regular file")
    if root is not None:
        base = Path(root).resolve(strict=True)
        lexical = unresolved.absolute()
        if base not in lexical.parents:
            raise VisualDescriptorError("Reference image is outside the project asset directory")
        parent = lexical.parent
        while parent != base:
            if parent.is_symlink():
                raise VisualDescriptorError("Symbolic-link reference directories are not accepted")
            parent = parent.parent
        if base not in path.parents:
            raise VisualDescriptorError("Reference image is outside the project asset directory")
    if path.stat().st_size <= 0 or path.stat().st_size > MAX_IMAGE_BYTES:
        raise VisualDescriptorError("Image must be non-empty and no larger than 100 MiB")
    return path


def _validate_vector(vector):
    if not isinstance(vector, (list, tuple)) or not vector or len(vector) > 4096:
        raise VisualDescriptorError("Descriptor must contain 1-4096 numeric features")
    result = []
    for value in vector:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise VisualDescriptorError("Descriptor features must be numeric")
        number = float(value)
        if not math.isfinite(number) or abs(number) > 1_000_000:
            raise VisualDescriptorError("Descriptor features must be finite and within ±1,000,000")
        result.append(number)
    return result


def _describe(provider, path):
    vector = _validate_vector(provider.describe(path))
    name = getattr(provider, "name", provider.__class__.__name__)
    version = getattr(provider, "version", "unspecified")
    if not isinstance(name, str) or not name.strip() or len(name) > 128:
        raise VisualDescriptorError("Descriptor provider name is invalid")
    if not isinstance(version, str) or not version.strip() or len(version) > 64:
        raise VisualDescriptorError("Descriptor provider version is invalid")
    return name, version, vector


def _distance(provider, left, right):
    if len(left) != len(right):
        raise VisualDescriptorError("Reference and frame descriptor dimensions differ")
    metric = getattr(provider, "distance", None)
    value = metric(left, right) if callable(metric) else (
        sum(abs(a - b) for a, b in zip(left, right)) / float(len(left))
    )
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise VisualDescriptorError("Descriptor distance must be numeric")
    value = float(value)
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise VisualDescriptorError("Descriptor distance must be finite and between 0 and 1")
    return value


def _selected_references(snapshot):
    by_usage = {}
    for item in snapshot["references"]:
        if item["status"] != "APPROVED":
            continue
        if item["usage"] not in {"identity", "prop", "visual_style"}:
            continue
        by_usage.setdefault(item["usage"], []).append(item)
    selected = []
    for usage, items in sorted(by_usage.items()):
        primary = [item for item in items if item["is_primary"]]
        selected.extend(primary or items[:1])
    return selected


def audit_shot_reference_similarity(studio, shot_id, threshold=DEFAULT_THRESHOLD,
                                    max_frames=DEFAULT_MAX_FRAMES, provider=None):
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
        raise VisualDescriptorError("threshold must be a finite number from 0 to 1")
    threshold = float(threshold)
    if not math.isfinite(threshold) or not 0.0 <= threshold <= 1.0:
        raise VisualDescriptorError("threshold must be a finite number from 0 to 1")
    if isinstance(max_frames, bool) or not isinstance(max_frames, int) or not 1 <= max_frames <= 5000:
        raise VisualDescriptorError("max_frames must be an integer from 1 to 5000")

    shot = studio.db.one("SELECT * FROM shots WHERE id=?", (shot_id,))
    if not shot:
        raise VisualDescriptorError("Shot not found")
    rows = studio.db.rows(
        "SELECT * FROM frames WHERE shot_id=? ORDER BY frame_no,id", (shot_id,)
    )
    if not rows:
        raise VisualDescriptorError("Shot has no registered frames to audit")
    if len(rows) > max_frames:
        raise VisualDescriptorError("Shot exceeds max_frames; raise the explicit limit to continue")

    snapshot = get_shot_references(studio, shot_id)
    references = _selected_references(snapshot)
    if not references:
        return {
            "shot_id": shot_id, "provider": "none", "provider_version": "none",
            "reference_count": 0, "frame_count": len(rows), "candidates": [],
            "note": "No approved primary character, prop or visual-style references are bound.",
            "automated_decision": False,
        }

    provider = provider or ColorLayoutDescriptor()
    project_root = (studio.root / studio.config["projects_dir"] / shot["project_id"]).resolve()
    assets_dir = project_root / "assets"
    reference_root_unresolved = assets_dir / "references"
    if assets_dir.is_symlink() or reference_root_unresolved.is_symlink():
        raise VisualDescriptorError("Symbolic-link reference directories are not accepted")
    reference_root = reference_root_unresolved.resolve(strict=True)
    if project_root not in reference_root.parents:
        raise VisualDescriptorError("Reference directory is outside the project")
    prepared = []
    provider_name = provider_version = None
    for item in references:
        path = _safe_image_path(item["stored_path"], reference_root)
        if path.stat().st_size != int(item["size_bytes"]):
            raise VisualDescriptorError("Reference asset size changed; re-import or revise the asset")
        hasher = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                hasher.update(chunk)
        digest = hasher.hexdigest()
        if digest != item["sha256"]:
            raise VisualDescriptorError("Reference asset hash changed; visual audit blocked")
        name, version, vector = _describe(provider, path)
        if provider_name is not None and (name, version) != (provider_name, provider_version):
            raise VisualDescriptorError("Descriptor provider identity changed during audit")
        provider_name, provider_version = name, version
        prepared.append((item, vector))

    candidates = []
    for row in rows:
        frame_path = _safe_image_path(row["path"])
        _, _, frame_vector = _describe(provider, frame_path)
        for item, reference_vector in prepared:
            distance = _distance(provider, frame_vector, reference_vector)
            if distance > threshold:
                category = {
                    "identity": "POSSIBLE_CHARACTER_APPEARANCE_DRIFT",
                    "prop": "POSSIBLE_PROP_APPEARANCE_DRIFT",
                    "visual_style": "POSSIBLE_VISUAL_STYLE_DRIFT",
                }[item["usage"]]
                candidates.append({
                    "category": category,
                    "frame_no": int(row["frame_no"]),
                    "reference_id": item["reference_asset_id"],
                    "reference_name": item["name"],
                    "reference_usage": item["usage"],
                    "reference_version": int(item["version"]),
                    "reference_sha256": item["sha256"],
                    "descriptor_provider": provider_name,
                    "descriptor_version": provider_version,
                    "normalized_distance": round(distance, 6),
                    "threshold": threshold,
                    "comparison": "mean_absolute_descriptor_distance",
                })
    return {
        "shot_id": shot_id, "provider": provider_name, "provider_version": provider_version,
        "reference_count": len(prepared), "frame_count": len(rows),
        "threshold": threshold, "candidates": candidates,
        "automated_decision": False,
        "note": "Color-layout descriptor candidates only; not semantic identity or clothing recognition. Human review is required; source frames and references are read-only.",
    }
