from __future__ import annotations

import base64
import json
import mimetypes
import math
import os
import socket
import time
import re
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


class ProviderError(RuntimeError):
    pass


LLM_MAX_RESPONSE_BYTES = 4 * 1024 * 1024
LLM_MAX_TIMEOUT_SECONDS = 600
MAX_IMAGE_INPUTS_PER_REQUEST = 6


def _validate_llm_timeout(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ProviderError("llm.timeout_seconds must be a number between 0 and 600")
    if value <= 0 or value > LLM_MAX_TIMEOUT_SECONDS or not math.isfinite(value):
        raise ProviderError("llm.timeout_seconds must be greater than 0 and at most 600")
    return value


def _safe_request_id(headers) -> str:
    value = headers.get("x-request-id", "") if headers else ""
    return re.sub(r"[^A-Za-z0-9._:-]", "", str(value))[:128]


def _validate_llm_retry_policy(max_retries, backoff_seconds):
    if isinstance(max_retries, bool) or not isinstance(max_retries, int):
        raise ProviderError("llm.max_retries must be an integer between 0 and 3")
    if max_retries < 0 or max_retries > 3:
        raise ProviderError("llm.max_retries must be an integer between 0 and 3")
    if (isinstance(backoff_seconds, bool)
            or not isinstance(backoff_seconds, (int, float))
            or backoff_seconds < 0
            or backoff_seconds > 10
            or not math.isfinite(backoff_seconds)):
        raise ProviderError("llm.retry_backoff_seconds must be between 0 and 10")
    return max_retries, float(backoff_seconds)


def _llm_retry_delay(headers, attempt: int, base_delay: float) -> float:
    delay = min(base_delay * (2 ** attempt), 30.0)
    retry_after = headers.get("Retry-After", "") if headers else ""
    try:
        server_delay = float(retry_after)
        if math.isfinite(server_delay) and server_delay >= 0:
            delay = max(delay, min(server_delay, 30.0))
    except (TypeError, ValueError):
        pass
    return delay


class LLMProvider(Protocol):
    def generate(self, messages: list[dict], config: dict | None = None) -> str: ...
    def health_check(self) -> dict: ...


@dataclass
class OpenAICompatibleProvider:
    base_url: str
    model: str
    api_key_env: str = "OPENAI_API_KEY"
    timeout: int = 90
    max_retries: int = 0
    retry_backoff_seconds: float = 0.5

    @property
    def endpoint(self) -> str:
        base = self.base_url.rstrip("/")
        return base if base.endswith("/chat/completions") else base + "/chat/completions"

    def _headers(self):
        key = os.environ.get(self.api_key_env, "").strip()
        if not key:
            raise ProviderError(f"API key environment variable is not set: {self.api_key_env}")
        return {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}

    def health_check(self) -> dict:
        return {"provider": "openai-compatible", "endpoint": self.endpoint,
                "model": self.model, "api_key_configured": bool(os.environ.get(self.api_key_env)),
                "network_tested": False,
                "note": "配置检查不代表远端服务已连通；实际连通性需通过真实请求验证。"}

    def generate(self, messages: list[dict], config: dict | None = None) -> str:
        cfg = config or {}
        timeout = _validate_llm_timeout(self.timeout)
        max_retries, backoff = _validate_llm_retry_policy(
            self.max_retries, self.retry_backoff_seconds
        )
        body = {"model": self.model, "messages": messages,
                "temperature": cfg.get("temperature", 0.4)}
        if cfg.get("max_tokens"):
            body["max_tokens"] = int(cfg["max_tokens"])
        req = urllib.request.Request(self.endpoint, data=json.dumps(body).encode("utf-8"),
                                     headers=self._headers(), method="POST")
        retryable_statuses = {429, 500, 502, 503, 504}
        payload = None
        for attempt in range(max_retries + 1):
            try:
                with _open_llm_provider_request(req, timeout=timeout) as resp:
                    raw_payload = resp.read(LLM_MAX_RESPONSE_BYTES + 1)
                    if len(raw_payload) > LLM_MAX_RESPONSE_BYTES:
                        raise ProviderError(
                            "Provider response exceeds the 4 MiB JSON response limit"
                        )
                    payload = json.loads(raw_payload.decode("utf-8"))
                break
            except urllib.error.HTTPError as exc:
                status = exc.code
                request_id = _safe_request_id(exc.headers)
                if status in retryable_statuses and attempt < max_retries:
                    delay = _llm_retry_delay(exc.headers, attempt, backoff)
                    exc.close()
                    if delay:
                        time.sleep(delay)
                    continue
                exc.close()
                suffix = f" (request id: {request_id})" if request_id else ""
                raise ProviderError(f"Provider returned HTTP {status}{suffix}") from None
            except urllib.error.URLError as exc:
                reason = exc.reason
                if isinstance(reason, (TimeoutError, socket.timeout)):
                    raise ProviderError("Provider request timed out") from None
                raise ProviderError("Provider connection failed") from None
            except (TimeoutError, socket.timeout):
                raise ProviderError("Provider request timed out") from None
            except UnicodeDecodeError:
                raise ProviderError("Provider returned a non-UTF-8 response") from None
            except json.JSONDecodeError:
                raise ProviderError("Provider returned invalid JSON") from None

        if not isinstance(payload, dict):
            raise ProviderError("Provider response must be a JSON object")
        choices = payload.get("choices")
        if not isinstance(choices, list) or not choices:
            raise ProviderError("Provider response must include a non-empty choices array")
        first = choices[0]
        if not isinstance(first, dict):
            raise ProviderError("Provider response choice must be an object")
        message = first.get("message")
        if not isinstance(message, dict):
            raise ProviderError("Provider response choice must include a message object")
        content = message.get("content")
        if isinstance(content, list):
            text_parts = []
            for item in content:
                if not isinstance(item, dict):
                    raise ProviderError("Provider response content items must be objects")
                part = item.get("text", "")
                if not isinstance(part, str):
                    raise ProviderError("Provider response content text must be a string")
                text_parts.append(part)
            content = "\n".join(text_parts)
        if not isinstance(content, str) or not content.strip():
            raise ProviderError("Provider returned empty or invalid assistant content")
        return content.strip()


@dataclass(frozen=True)
class GeneratedImage:
    data: bytes
    mime_type: str
    provider: str
    model: str
    request_id: str = ""
    revised_prompt: str = ""


class ImageGenerationProvider(Protocol):
    def generate_image(self, prompt: str, reference_images: list[str | Path],
                       config: dict | None = None) -> GeneratedImage: ...

    def health_check(self) -> dict: ...


class _NoProviderRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Reject redirects for authenticated Provider API requests."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ProviderError(
            "Authenticated Provider API redirects are disabled; configure the final endpoint URL"
        )


def _open_image_provider_request(request, timeout: int):
    opener = urllib.request.build_opener(_NoProviderRedirectHandler())
    return opener.open(request, timeout=timeout)


def _open_llm_provider_request(request, timeout: int):
    opener = urllib.request.build_opener(_NoProviderRedirectHandler())
    return opener.open(request, timeout=timeout)


class _AllowedHostRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self, allowed_hosts: set[str]):
        super().__init__()
        self.allowed_hosts = allowed_hosts

    @staticmethod
    def _origin(url: str) -> tuple[str, str, int | None]:
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ProviderError("Image download redirect URL is invalid")
        if parsed.username is not None or parsed.password is not None:
            raise ProviderError("Image download redirect URL must not contain credentials")
        try:
            port = parsed.port
        except ValueError as exc:
            raise ProviderError("Image download redirect URL has an invalid port") from exc
        return parsed.scheme.lower(), parsed.hostname.lower(), port

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Validate URL structure before allow-list matching so userinfo cannot
        # be hidden behind a generic host rejection.
        new_origin = self._origin(newurl)
        parsed = urllib.parse.urlsplit(newurl)
        new_host = parsed.netloc.lower()
        if new_host not in self.allowed_hosts:
            raise ProviderError("Image download redirect target is not allow-listed")
        old_origin = self._origin(req.full_url)
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected is not None and old_origin != new_origin:
            # urllib's default redirect handler can retain custom headers.
            # Strip credentials and cookies whenever the redirect changes origin.
            for header_map in (redirected.headers, redirected.unredirected_hdrs):
                for key in list(header_map):
                    if key.lower() in {"authorization", "proxy-authorization", "cookie"}:
                        header_map.pop(key, None)
        return redirected


@dataclass
class OpenAICompatibleImageProvider:
    """OpenAI-compatible multipart /images/edits adapter.

    The adapter sends both endpoint keyframes as image references. The remote
    model is responsible for interpreting the interpolation prompt; this is
    not a deterministic optical-flow or geometric interpolation algorithm.
    """

    base_url: str
    model: str
    api_key_env: str = "OPENAI_API_KEY"
    timeout: int = 180
    image_field_name: str = "image[]"

    @property
    def endpoint(self) -> str:
        base = self.base_url.rstrip("/")
        return base if base.endswith("/images/edits") else base + "/images/edits"

    def _headers(self) -> dict:
        headers = {}
        if self.api_key_env:
            key = os.environ.get(self.api_key_env, "").strip()
            if not key:
                raise ProviderError(
                    f"API key environment variable is not set: {self.api_key_env}"
                )
            headers["Authorization"] = f"Bearer {key}"
        return headers

    def health_check(self) -> dict:
        return {
            "provider": "openai-compatible-image-edit",
            "endpoint": self.endpoint,
            "model": self.model,
            "api_key_configured": (
                not self.api_key_env or bool(os.environ.get(self.api_key_env))
            ),
            "network_tested": False,
            "note": "仅检查本地配置；不会调用远端图片服务，也不会产生费用。",
        }

    @staticmethod
    def _multipart(fields: dict, image_field: str,
                   reference_images: list[str | Path]) -> tuple[bytes, str]:
        boundary = "----AIAnimationStudio" + uuid.uuid4().hex
        chunks = []

        def add_field(name: str, value: str):
            chunks.extend([
                f"--{boundary}\r\n".encode("ascii"),
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("utf-8"),
                str(value).encode("utf-8"),
                b"\r\n",
            ])

        for name, value in fields.items():
            if value is not None and value != "":
                add_field(name, str(value))

        if not reference_images:
            raise ProviderError("At least one reference image is required for image editing")
        if len(reference_images) > MAX_IMAGE_INPUTS_PER_REQUEST:
            raise ProviderError(
                "At most six image inputs are supported per request (two keyframes plus four Shot references)"
            )
        if not re.fullmatch(r"[A-Za-z0-9_\[\]-]{1,64}", image_field):
            raise ProviderError("image_field_name contains unsupported characters")

        for item in reference_images:
            unresolved_path = Path(item).expanduser()
            if unresolved_path.is_symlink():
                raise ProviderError("Reference image symbolic links are not accepted")
            try:
                path = unresolved_path.resolve(strict=True)
            except OSError:
                raise ProviderError("Reference image does not exist") from None
            if not path.is_file():
                raise ProviderError("Reference image does not exist")
            if not re.fullmatch(r"[A-Za-z0-9_\[\]-]{1,64}", image_field):
                raise ProviderError("image_field_name contains unsupported characters")
            if path.stat().st_size > 25 * 1024 * 1024:
                raise ProviderError(f"Reference image exceeds 25 MiB: {path.name}")
            with path.open("rb") as image_stream:
                image_data = image_stream.read(25 * 1024 * 1024 + 1)
            if len(image_data) > 25 * 1024 * 1024:
                raise ProviderError(f"Reference image exceeds 25 MiB: {path.name}")
            mime_type = OpenAICompatibleImageProvider._detect_mime(image_data)
            safe_filename = re.sub(r"[^A-Za-z0-9._-]", "_", path.name)[:128] or "reference-image"
            chunks.extend([
                f"--{boundary}\r\n".encode("ascii"),
                (f'Content-Disposition: form-data; name="{image_field}"; '
                 f'filename="{safe_filename}"\r\n').encode("ascii"),
                f"Content-Type: {mime_type}\r\n\r\n".encode("ascii"),
                image_data,
                b"\r\n",
            ])
        chunks.append(f"--{boundary}--\r\n".encode("ascii"))
        return b"".join(chunks), boundary

    @staticmethod
    def _detect_mime(data: bytes) -> str:
        if data.startswith(b"\x89PNG\r\n\x1a\n"):
            return "image/png"
        if data.startswith(b"\xff\xd8\xff"):
            return "image/jpeg"
        if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            return "image/webp"
        raise ProviderError("Image provider returned an unsupported or invalid image payload")

    def _download_url(self, image_url: str, config: dict) -> bytes:
        parsed = urllib.parse.urlparse(image_url)
        if parsed.scheme not in {"https", "http"} or not parsed.netloc:
            raise ProviderError("Image provider returned an invalid download URL")
        endpoint_host = urllib.parse.urlparse(self.endpoint).netloc.lower()
        allowed = {endpoint_host}
        allowed.update(
            str(host).strip().lower()
            for host in config.get("allowed_download_hosts", [])
            if str(host).strip()
        )
        if parsed.netloc.lower() not in allowed:
            raise ProviderError(
                "Image URL host is not allow-listed; use base64 responses or configure "
                "image_generation.allowed_download_hosts"
            )
        opener = urllib.request.build_opener(_AllowedHostRedirectHandler(allowed))
        # Never forward the provider API key to a separately allow-listed asset host.
        download_headers = self._headers() if parsed.netloc.lower() == endpoint_host else {}
        request = urllib.request.Request(image_url, headers=download_headers, method="GET")
        try:
            with opener.open(request, timeout=self.timeout) as response:
                if response.geturl() and urllib.parse.urlparse(response.geturl()).netloc.lower() not in allowed:
                    raise ProviderError("Image download redirected to a non-allow-listed host")
                data = response.read(50 * 1024 * 1024 + 1)
        except urllib.error.HTTPError as exc:
            raise ProviderError(f"Image download HTTP {exc.code}") from exc
        except urllib.error.URLError as exc:
            raise ProviderError(f"Image download failed: {exc.reason}") from exc
        if len(data) > 50 * 1024 * 1024:
            raise ProviderError("Generated image exceeds the 50 MiB response limit")
        return data

    def generate_image(self, prompt: str, reference_images: list[str | Path],
                       config: dict | None = None) -> GeneratedImage:
        cfg = config or {}
        if not isinstance(prompt, str) or not prompt.strip():
            raise ProviderError("Image generation prompt must not be empty")
        fields = {
            "model": self.model,
            "prompt": prompt.strip(),
            "n": 1,
            "size": cfg.get("size", ""),
            "quality": cfg.get("quality", ""),
            "output_format": cfg.get("output_format", ""),
            "response_format": cfg.get("response_format", ""),
        }
        body, boundary = self._multipart(fields, self.image_field_name, reference_images)
        headers = self._headers()
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
        request = urllib.request.Request(self.endpoint, data=body, headers=headers, method="POST")
        try:
            if self.timeout <= 0:
                raise ProviderError("Image provider timeout_seconds must be positive")
            with _open_image_provider_request(request, timeout=self.timeout) as response:
                raw_payload = response.read(70 * 1024 * 1024 + 1)
                if len(raw_payload) > 70 * 1024 * 1024:
                    raise ProviderError("Image provider JSON response exceeds the 70 MiB limit")
                payload = json.loads(raw_payload.decode("utf-8"))
                request_id = response.headers.get("x-request-id", "")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:2000]
            raise ProviderError(f"Image provider HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise ProviderError(f"Image provider connection failed: {exc.reason}") from exc
        except json.JSONDecodeError as exc:
            raise ProviderError("Image provider returned invalid JSON") from exc

        try:
            if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                raise ProviderError("Image provider response must include a data array")
            item = payload["data"][0]
            if not isinstance(item, dict):
                raise ProviderError("Image provider data item must be an object")
            if item.get("b64_json"):
                data = base64.b64decode(item["b64_json"], validate=True)
            elif item.get("url"):
                data = self._download_url(item["url"], cfg)
            else:
                raise ProviderError("Image provider response contains neither b64_json nor url")
        except (KeyError, IndexError, TypeError, ValueError, AttributeError) as exc:
            if isinstance(exc, ProviderError):
                raise
            raise ProviderError(f"Unexpected image provider response: {exc}") from exc
        if not data or len(data) > 50 * 1024 * 1024:
            raise ProviderError("Image provider returned an empty or oversized image")
        return GeneratedImage(
            data=data,
            mime_type=self._detect_mime(data),
            provider="openai-compatible-image-edit",
            model=str(payload.get("model") or self.model),
            request_id=str(request_id or payload.get("id") or ""),
            revised_prompt=str(item.get("revised_prompt") or ""),
        )


def build_provider(config: dict) -> LLMProvider:
    from .video_policy import PolicyViolationError, assert_ai_video_prohibited
    llm = config.get("llm", {})
    provider = llm.get("provider", "none")
    try:
        assert_ai_video_prohibited(provider, "llm.provider")
        assert_ai_video_prohibited(llm.get("model"), "llm.model")
    except PolicyViolationError as exc:
        raise ProviderError(str(exc)) from exc
    if provider in ("openai-compatible", "openai_compatible"):
        if not llm.get("base_url") or not llm.get("model"):
            raise ProviderError("llm.base_url and llm.model must be configured")
        timeout = _validate_llm_timeout(llm.get("timeout_seconds", 90))
        max_retries, backoff = _validate_llm_retry_policy(
            llm.get("max_retries", 0), llm.get("retry_backoff_seconds", 0.5)
        )
        return OpenAICompatibleProvider(
            llm["base_url"], llm["model"],
            llm.get("api_key_env", "OPENAI_API_KEY"),
            timeout, max_retries, backoff
        )
    raise ProviderError("No supported LLM provider configured. Set llm.provider to 'openai-compatible'.")


def build_image_provider(config: dict) -> ImageGenerationProvider:
    from .video_policy import PolicyViolationError, assert_ai_video_prohibited
    image_config = config.get("image_generation", {})
    provider = image_config.get("provider", "none")
    try:
        assert_ai_video_prohibited(provider, "image_generation.provider")
        assert_ai_video_prohibited(image_config.get("model"), "image_generation.model")
    except PolicyViolationError as exc:
        raise ProviderError(str(exc)) from exc
    if provider in ("openai-compatible", "openai_compatible", "openai-compatible-image-edit"):
        if not image_config.get("base_url") or not image_config.get("model"):
            raise ProviderError(
                "image_generation.base_url and image_generation.model must be configured"
            )
        return OpenAICompatibleImageProvider(
            base_url=image_config["base_url"],
            model=image_config["model"],
            api_key_env=image_config.get("api_key_env", "OPENAI_API_KEY"),
            timeout=int(image_config.get("timeout_seconds", 180)),
            image_field_name=image_config.get("image_field_name", "image[]"),
        )
    raise ProviderError(
        "No supported image provider configured. Set image_generation.provider to "
        "'openai-compatible'."
    )


def build_video_provider(_config: dict | None = None):
    """Explicitly reject AI video-generation provider requests."""
    raise ProviderError(
        "AI video generation is prohibited by project policy. "
        "No video-generation provider is supported or enabled."
    )
