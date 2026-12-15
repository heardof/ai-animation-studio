"""Explainable visual descriptors for Shot/reference consistency review.

The built-in descriptor is a lightweight color-layout heuristic, not a semantic
vision model. Providers can be replaced with a validated embedding implementation.
"""
from __future__ import annotations

import base64
import hashlib
import json
import math
import mimetypes
import os
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Protocol

from .shot_references import get_shot_references

MAX_IMAGE_BYTES = 100 * 1024 * 1024
MAX_IMAGE_PIXELS = 100_000_000
DEFAULT_THRESHOLD = 0.22
DEFAULT_MAX_FRAMES = 500
MAX_EMBEDDING_IMAGE_BYTES = 8 * 1024 * 1024
MAX_EMBEDDING_RESPONSE_BYTES = 4 * 1024 * 1024
MAX_EMBEDDING_TIMEOUT_SECONDS = 120
_ALLOWED_IMAGE_MIME_TYPES = {"image/png", "image/jpeg", "image/webp", "image/gif", "image/bmp", "image/tiff"}


class VisualDescriptorError(ValueError):
    pass


class VisualDescriptorProvider(Protocol):
    name: str
    version: str

    def describe(self, image_path: Path) -> list[float]:
        """Return a stable, finite, normalized feature vector (values 0..1)."""
        ...


class ColorLayoutDescriptor:
    """4x4 RGB layout plus per-channel 8-bin histograms."""

    name = "builtin-color-layout"
    version = "1"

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



class _NoEmbeddingRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise VisualDescriptorError("Embedding provider redirects are disabled")


def _open_visual_embedding_request(request, timeout):
    opener = urllib.request.build_opener(_NoEmbeddingRedirectHandler())
    return opener.open(request, timeout=timeout)


def _safe_embedding_request_id(value):
    return re.sub(r"[^A-Za-z0-9._:-]", "", str(value or ""))[:128]


def _validate_embedding_timeout(value):
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or not 1 <= value <= MAX_EMBEDDING_TIMEOUT_SECONDS):
        raise VisualDescriptorError(
            "Embedding timeout must be a finite number between 1 and 120 seconds"
        )
    return float(value)


def _validate_embedding_endpoint(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 2048:
        raise VisualDescriptorError("Embedding endpoint must be a non-empty URL")
    parsed = urllib.parse.urlsplit(value.strip())
    if (parsed.scheme not in {"https", "http"} or not parsed.hostname
            or parsed.username is not None or parsed.password is not None
            or parsed.query or parsed.fragment):
        raise VisualDescriptorError("Embedding endpoint URL is invalid")
    if parsed.scheme == "http" and parsed.hostname.lower() not in {
            "localhost", "127.0.0.1", "::1"}:
        raise VisualDescriptorError("HTTPS is required for non-loopback embedding endpoints")
    path = parsed.path.rstrip("/")
    if not path.endswith("/embeddings"):
        path += "/embeddings"
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, path, "", ""))


class HTTPVisualEmbeddingProvider:
    """Opt-in JSON image-embedding adapter.

    Request: {"model": "...", "input": {"type": "image", "mime_type": "...",
              "data_base64": "..."}}
    Response: {"data": [{"embedding": [finite numbers]}], "model": "...", "id": "..."}
    The service must implement this image-input contract; text-only embedding APIs
    are not assumed to be compatible.
    """

    name = "http-visual-embedding"
    allow_signed_features = True
    metric_name = "cosine_distance"

    def __init__(self, endpoint, model, api_key_env="", timeout=30,
                 allow_network_upload=False):
        if allow_network_upload is not True:
            raise VisualDescriptorError(
                "Network image upload is disabled; pass --allow-network-upload explicitly"
            )
        if not isinstance(model, str) or not model.strip() or len(model) > 128:
            raise VisualDescriptorError("Embedding model name must be 1-128 characters")
        if (not isinstance(api_key_env, str) or len(api_key_env) > 128
                or (api_key_env and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", api_key_env))):
            raise VisualDescriptorError("Embedding API-key environment variable name is invalid")
        self.endpoint = _validate_embedding_endpoint(endpoint)
        self.model = model.strip()
        self.version = self.model[:64]
        self.api_key_env = api_key_env
        self.timeout = _validate_embedding_timeout(timeout)
        self.last_request_id = ""
        self.last_response_model = ""

    def health_check(self):
        return {
            "provider": self.name,
            "model": self.model,
            "endpoint_configured": True,
            "api_key_configured": bool(
                self.api_key_env and os.environ.get(self.api_key_env, "").strip()
            ),
            "network_tested": False,
            "network_upload_enabled": True,
            "note": "This check sends no request; an audit uploads selected references and frame images.",
        }

    def distance(self, left, right):
        if len(left) != len(right):
            raise VisualDescriptorError("Reference and frame embedding dimensions differ")
        left_norm = math.sqrt(sum(value * value for value in left))
        right_norm = math.sqrt(sum(value * value for value in right))
        if left_norm <= 0 or right_norm <= 0:
            raise VisualDescriptorError("Embedding vectors must have non-zero magnitude")
        cosine = sum(a * b for a, b in zip(left, right)) / (left_norm * right_norm)
        cosine = max(-1.0, min(1.0, cosine))
        return (1.0 - cosine) / 2.0

    def describe(self, image_path):
        path = _safe_image_path(image_path)
        if path.stat().st_size > MAX_EMBEDDING_IMAGE_BYTES:
            raise VisualDescriptorError("Image exceeds the 8 MiB embedding upload limit")
        mime_type, _ = mimetypes.guess_type(path.name)
        if mime_type not in _ALLOWED_IMAGE_MIME_TYPES:
            raise VisualDescriptorError(
                "Embedding upload supports PNG, JPEG, WebP, GIF, BMP or TIFF"
            )
        api_key = ""
        if self.api_key_env:
            api_key = os.environ.get(self.api_key_env, "").strip()
            if not api_key:
                raise VisualDescriptorError(
                    "Embedding API-key environment variable is not set: " + self.api_key_env
                )
        try:
            raw = path.read_bytes()
            payload = {
                "model": self.model,
                "input": {
                    "type": "image",
                    "mime_type": mime_type,
                    "data_base64": base64.b64encode(raw).decode("ascii"),
                },
            }
            headers = {"Content-Type": "application/json", "Accept": "application/json"}
            if api_key:
                headers["Authorization"] = "Bearer " + api_key
            request = urllib.request.Request(
                self.endpoint, data=json.dumps(payload, separators=(",", ":")).encode("utf-8"),
                headers=headers, method="POST"
            )
            with _open_visual_embedding_request(request, timeout=self.timeout) as response:
                raw_response = response.read(MAX_EMBEDDING_RESPONSE_BYTES + 1)
                response_request_id = response.headers.get("x-request-id", "")
            if len(raw_response) > MAX_EMBEDDING_RESPONSE_BYTES:
                raise VisualDescriptorError("Embedding response exceeds the 4 MiB JSON limit")
        except VisualDescriptorError:
            raise
        except urllib.error.HTTPError as exc:
            status = exc.code
            request_id = _safe_embedding_request_id(exc.headers.get("x-request-id", ""))
            exc.close()
            suffix = " (request id: %s)" % request_id if request_id else ""
            raise VisualDescriptorError(
                "Embedding provider returned HTTP %s%s" % (status, suffix)
            ) from None
        except urllib.error.URLError as exc:
            reason = exc.reason
            if isinstance(reason, (TimeoutError, socket.timeout)):
                raise VisualDescriptorError("Embedding provider request timed out") from None
            raise VisualDescriptorError("Embedding provider connection failed") from None
        except (TimeoutError, socket.timeout):
            raise VisualDescriptorError("Embedding provider request timed out") from None
        except OSError:
            raise VisualDescriptorError("Unable to read image or embedding response") from None

        try:
            result = json.loads(raw_response.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise VisualDescriptorError("Embedding provider returned invalid UTF-8 JSON") from None
        if not isinstance(result, dict):
            raise VisualDescriptorError("Embedding response must be a JSON object")
        data = result.get("data")
        if not isinstance(data, list) or len(data) != 1 or not isinstance(data[0], dict):
            raise VisualDescriptorError("Embedding response must contain exactly one data item")
        embedding = _validate_vector(data[0].get("embedding"), allow_signed=True)
        if math.sqrt(sum(value * value for value in embedding)) <= 0:
            raise VisualDescriptorError("Embedding vector must have non-zero magnitude")
        response_model = result.get("model", self.model)
        if not isinstance(response_model, str) or not response_model.strip() or len(response_model) > 128:
            raise VisualDescriptorError("Embedding response model metadata is invalid")
        payload_request_id = result.get("id", "")
        if not isinstance(payload_request_id, str):
            payload_request_id = ""
        self.last_request_id = (
            _safe_embedding_request_id(response_request_id)
            or _safe_embedding_request_id(payload_request_id)
        )
        self.last_response_model = response_model.strip()
        return embedding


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


def _validate_vector(vector, allow_signed=False):
    if not isinstance(vector, (list, tuple)) or not vector or len(vector) > 4096:
        raise VisualDescriptorError("Descriptor must contain 1-4096 numeric features")
    result = []
    for value in vector:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise VisualDescriptorError("Descriptor features must be numeric")
        number = float(value)
        if not math.isfinite(number):
            raise VisualDescriptorError("Descriptor features must be finite")
        if allow_signed:
            if abs(number) > 1000000:
                raise VisualDescriptorError("Embedding features exceed the supported magnitude")
        elif not 0.0 <= number <= 1.0:
            raise VisualDescriptorError("Descriptor features must be values from 0 to 1")
        result.append(number)
    return result


def _describe(provider, path):
    vector = _validate_vector(
        provider.describe(path), allow_signed=bool(getattr(provider, "allow_signed_features", False))
    )
    name = getattr(provider, "name", provider.__class__.__name__)
    version = getattr(provider, "version", "unspecified")
    if not isinstance(name, str) or not name.strip() or len(name) > 128:
        raise VisualDescriptorError("Descriptor provider name is invalid")
    if not isinstance(version, str) or not version.strip() or len(version) > 64:
        raise VisualDescriptorError("Descriptor provider version is invalid")
    return name, version, vector


def _distance(left, right):
    if len(left) != len(right):
        raise VisualDescriptorError("Reference and frame descriptor dimensions differ")
    return sum(abs(a - b) for a, b in zip(left, right)) / float(len(left))


def _file_sha256(path):
    hasher = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _selected_references(snapshot):
    by_usage = {}
    for item in snapshot["references"]:
        if item["status"] != "APPROVED":
            continue
        if item["usage"] not in {"identity", "environment", "prop", "visual_style"}:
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
            "note": "No approved primary character, scene/environment, prop or visual-style references are bound.",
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
        prepared.append((
            item, vector,
            _safe_embedding_request_id(getattr(provider, "last_request_id", "")),
            str(getattr(provider, "last_response_model", ""))[:128],
        ))

    candidates = []
    for row in rows:
        frame_path = _safe_image_path(row["path"])
        _, _, frame_vector = _describe(provider, frame_path)
        frame_request_id = _safe_embedding_request_id(
            getattr(provider, "last_request_id", "")
        )
        response_model = str(getattr(provider, "last_response_model", ""))[:128]
        frame_digest = _file_sha256(frame_path)
        for item, reference_vector, reference_request_id, reference_response_model in prepared:
            distance_fn = getattr(provider, "distance", None)
            distance = distance_fn(frame_vector, reference_vector) if callable(distance_fn) else _distance(
                frame_vector, reference_vector
            )
            if (isinstance(distance, bool) or not isinstance(distance, (int, float))
                    or not math.isfinite(distance) or not 0.0 <= float(distance) <= 1.0):
                raise VisualDescriptorError("Descriptor distance must be a finite value from 0 to 1")
            distance = float(distance)
            if distance > threshold:
                category = {
                    "identity": "POSSIBLE_CHARACTER_APPEARANCE_DRIFT",
                    "environment": "POSSIBLE_SCENE_ENVIRONMENT_DRIFT",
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
                    "comparison": getattr(
                        provider, "metric_name", "mean_absolute_descriptor_distance"
                    ),
                    "frame_sha256": frame_digest,
                    "frame_request_id": frame_request_id or None,
                    "reference_request_id": reference_request_id or None,
                    "response_model": response_model or reference_response_model or None,
                })
    return {
        "shot_id": shot_id, "provider": provider_name, "provider_version": provider_version,
        "reference_count": len(prepared), "frame_count": len(rows),
        "threshold": threshold, "candidates": candidates,
        "automated_decision": False,
        "note": "Descriptor similarity candidates only; they do not certify character identity, clothing, scene correctness or camera continuity. Human review is required; source frames and references are read-only.",
    }
