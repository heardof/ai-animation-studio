"""Guarded HTTP adapter for image-embedding services.

The endpoint contract is intentionally small and explicit. No network request is
made until describe() is called by an explicitly selected provider.
"""
from __future__ import annotations

import base64
import io
import json
import math
import os
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .visual_descriptors import (
    ColorLayoutDescriptor, MAX_IMAGE_PIXELS,
    VisualDescriptorError, _validate_vector,
)

MAX_EMBEDDING_IMAGE_BYTES = 25 * 1024 * 1024
MAX_EMBEDDING_RESPONSE_BYTES = 1024 * 1024
MAX_EMBEDDING_TIMEOUT_SECONDS = 120


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise VisualDescriptorError(
            "Visual embedding endpoint redirects are disabled; configure the final endpoint URL"
        )


def _validate_endpoint(endpoint, allow_http):
    if not isinstance(endpoint, str) or not endpoint.strip() or len(endpoint) > 2048:
        raise VisualDescriptorError("visual_embedding.endpoint must be a valid HTTPS URL")
    try:
        parsed = urllib.parse.urlsplit(endpoint.strip())
    except ValueError:
        raise VisualDescriptorError("visual_embedding.endpoint URL is malformed") from None
    if parsed.scheme not in {"https", "http"} or not parsed.hostname:
        raise VisualDescriptorError("visual_embedding.endpoint must use HTTPS or explicitly allowed HTTP")
    if parsed.username is not None or parsed.password is not None or parsed.fragment or parsed.query:
        raise VisualDescriptorError("visual_embedding.endpoint must not contain credentials, query parameters or a fragment")
    try:
        parsed.port
    except ValueError:
        raise VisualDescriptorError("visual_embedding.endpoint has an invalid port") from None
    if parsed.scheme == "http" and not allow_http:
        raise VisualDescriptorError("HTTP visual embedding requires explicit allow_http=true")
    return endpoint.strip()


def _validate_positive_int(value, name, maximum):
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= maximum:
        raise VisualDescriptorError("%s must be an integer from 1 to %d" % (name, maximum))
    return value


def _image_mime(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    raise VisualDescriptorError("Visual embedding input must be a valid PNG, JPEG or WebP image")


def _cosine_distance(left, right):
    if len(left) != len(right):
        raise VisualDescriptorError("Reference and frame embedding dimensions differ")
    dot = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    if left_norm == 0.0 or right_norm == 0.0:
        raise VisualDescriptorError("Embedding provider returned a zero-length vector")
    cosine = max(-1.0, min(1.0, dot / (left_norm * right_norm)))
    return (1.0 - cosine) / 2.0


class HTTPVisualEmbeddingProvider:
    """POST base64 image bytes and return a normalized embedding distance.

    Request JSON:
      {"model": "...", "input": {"mime_type": "...", "image_base64": "..."}}

    Response JSON accepts either {"embedding": [...], "version": "..."} or
    {"data": [{"embedding": [...]}], "version": "..."}.
    """

    name = "http-image-embedding"

    def __init__(self, endpoint, model, api_key_env="", timeout_seconds=30,
                 max_image_bytes=MAX_EMBEDDING_IMAGE_BYTES,
                 max_response_bytes=MAX_EMBEDDING_RESPONSE_BYTES,
                 allow_http=False):
        if not isinstance(model, str) or not model.strip() or len(model.strip()) > 200:
            raise VisualDescriptorError("visual_embedding.model must contain 1-200 characters")
        if not isinstance(allow_http, bool):
            raise VisualDescriptorError("visual_embedding.allow_http must be a boolean")
        if (isinstance(timeout_seconds, bool)
                or not isinstance(timeout_seconds, (int, float))
                or not math.isfinite(timeout_seconds)
                or not 0 < timeout_seconds <= MAX_EMBEDDING_TIMEOUT_SECONDS):
            raise VisualDescriptorError("visual_embedding.timeout_seconds must be greater than 0 and at most 120")
        if not isinstance(api_key_env, str) or (
            api_key_env and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,127}", api_key_env)
        ):
            raise VisualDescriptorError("visual_embedding.api_key_env is invalid")
        self.endpoint = _validate_endpoint(endpoint, allow_http)
        if urllib.parse.urlsplit(self.endpoint).scheme == "http" and api_key_env:
            raise VisualDescriptorError("HTTP embedding endpoints must not use API-key authentication; use HTTPS")
        self.model = model.strip()
        self.version = self.model
        self.api_key_env = api_key_env
        self.timeout = float(timeout_seconds)
        self.max_image_bytes = _validate_positive_int(
            max_image_bytes, "visual_embedding.max_image_bytes", MAX_EMBEDDING_IMAGE_BYTES
        )
        self.max_response_bytes = _validate_positive_int(
            max_response_bytes, "visual_embedding.max_response_bytes", MAX_EMBEDDING_RESPONSE_BYTES
        )

    def health_check(self):
        return {
            "provider": self.name,
            "endpoint": self.endpoint,
            "model": self.model,
            "api_key_configured": (not self.api_key_env or bool(os.environ.get(self.api_key_env, "").strip())),
            "network_tested": False,
            "note": "Only local configuration is checked; no network request is sent.",
        }

    def describe(self, image_path):
        unresolved = Path(image_path).expanduser()
        if unresolved.is_symlink():
            raise VisualDescriptorError("Symbolic-link images are not accepted")
        try:
            path = unresolved.resolve(strict=True)
        except (OSError, RuntimeError):
            raise VisualDescriptorError("Visual embedding image is missing or inaccessible") from None
        if not path.is_file():
            raise VisualDescriptorError("Visual embedding input must be a regular file")
        size = path.stat().st_size
        if size <= 0 or size > self.max_image_bytes:
            raise VisualDescriptorError("Visual embedding image exceeds the configured byte limit")
        with path.open("rb") as stream:
            image_data = stream.read(self.max_image_bytes + 1)
        if len(image_data) > self.max_image_bytes:
            raise VisualDescriptorError("Visual embedding image exceeds the configured byte limit")
        mime_type = _image_mime(image_data)

        try:
            from PIL import Image
            with Image.open(io.BytesIO(image_data)) as image:
                if image.width <= 0 or image.height <= 0 or image.width * image.height > MAX_IMAGE_PIXELS:
                    raise VisualDescriptorError("Visual embedding image exceeds the 100 MP decode limit")
                image.verify()
        except ImportError as exc:
            raise VisualDescriptorError("Pillow is required; install ai-animation-studio[images]") from exc
        except VisualDescriptorError:
            raise
        except Exception:
            raise VisualDescriptorError("Visual embedding image could not be inspected") from None

        payload = json.dumps({
            "model": self.model,
            "input": {
                "mime_type": mime_type,
                "image_base64": base64.b64encode(image_data).decode("ascii"),
            },
        }, separators=(",", ":")).encode("utf-8")
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.api_key_env:
            key = os.environ.get(self.api_key_env, "").strip()
            if not key:
                raise VisualDescriptorError(
                    "Visual embedding API key environment variable is not configured"
                )
            headers["Authorization"] = "Bearer " + key
        request = urllib.request.Request(
            self.endpoint, data=payload, headers=headers, method="POST"
        )
        opener = urllib.request.build_opener(_NoRedirectHandler())
        try:
            with opener.open(request, timeout=self.timeout) as response:
                content_type = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
                if content_type not in {"application/json", "application/vnd.api+json"}:
                    raise VisualDescriptorError("Visual embedding provider returned a non-JSON response")
                raw = response.read(self.max_response_bytes + 1)
                if len(raw) > self.max_response_bytes:
                    raise VisualDescriptorError("Visual embedding response exceeds the configured size limit")
        except urllib.error.HTTPError as exc:
            status = exc.code
            exc.close()
            raise VisualDescriptorError("Visual embedding provider returned HTTP %d" % status) from None
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                raise VisualDescriptorError("Visual embedding request timed out") from None
            raise VisualDescriptorError("Visual embedding connection failed") from None
        except (TimeoutError, socket.timeout):
            raise VisualDescriptorError("Visual embedding request timed out") from None
        except VisualDescriptorError:
            raise
        except Exception:
            raise VisualDescriptorError("Visual embedding request failed") from None

        try:
            result = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise VisualDescriptorError("Visual embedding provider returned invalid JSON") from None
        if not isinstance(result, dict):
            raise VisualDescriptorError("Visual embedding response must be a JSON object")
        response_model = result.get("model")
        if response_model is not None and response_model != self.model:
            raise VisualDescriptorError("Visual embedding provider returned an unexpected model")
        version = result.get("version")
        if version is not None:
            if not isinstance(version, str) or not version.strip() or len(version) > 128:
                raise VisualDescriptorError("Visual embedding provider version is invalid")
            self.version = version.strip()
        embedding = result.get("embedding")
        if embedding is None:
            data = result.get("data")
            if isinstance(data, list) and data and isinstance(data[0], dict):
                embedding = data[0].get("embedding")
        return _validate_vector(embedding)

    @staticmethod
    def distance(left, right):
        return _cosine_distance(left, right)


def build_visual_embedding_provider(config):
    settings = config.get("visual_embedding", {}) if isinstance(config, dict) else {}
    if not isinstance(settings, dict):
        raise VisualDescriptorError("visual_embedding configuration must be an object")
    kind = settings.get("provider", "builtin")
    if kind == "builtin":
        return ColorLayoutDescriptor()
    if kind == "http-json":
        return HTTPVisualEmbeddingProvider(
            endpoint=settings.get("endpoint", ""),
            model=settings.get("model", ""),
            api_key_env=settings.get("api_key_env", ""),
            timeout_seconds=settings.get("timeout_seconds", 30),
            max_image_bytes=settings.get("max_image_bytes", MAX_EMBEDDING_IMAGE_BYTES),
            max_response_bytes=settings.get("max_response_bytes", MAX_EMBEDDING_RESPONSE_BYTES),
            allow_http=settings.get("allow_http", False),
        )
    raise VisualDescriptorError("visual_embedding.provider must be builtin or http-json")
