import base64
import io
import json
import urllib.error
import urllib.request

import pytest

from studio.visual_descriptors import HTTPVisualEmbeddingProvider, VisualDescriptorError


class FakeResponse:
    def __init__(self, payload, headers=None):
        self.payload = payload
        self.headers = headers or {}

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self, size=-1):
        return self.payload[:size]


def _image(tmp_path, data=b"tiny-image-data", suffix=".png"):
    path = tmp_path / ("sample" + suffix)
    path.write_bytes(data)
    return path


def test_http_provider_sends_opted_in_image_and_records_provenance(tmp_path, monkeypatch):
    image = _image(tmp_path, b"fake-png-content")
    monkeypatch.setenv("VISUAL_TEST_KEY", "not-a-real-secret")
    seen = {}

    def fake_open(request, timeout):
        seen["url"] = request.full_url
        seen["timeout"] = timeout
        seen["headers"] = request.headers
        seen["body"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse(
            json.dumps({
                "model": "vision-embedding-2026-01",
                "id": "response-123",
                "data": [{"embedding": [0.25, -0.5, 0.75]}],
            }).encode("utf-8"),
            {"x-request-id": "header-request-456"},
        )

    monkeypatch.setattr("studio.visual_descriptors._open_visual_embedding_request", fake_open)
    provider = HTTPVisualEmbeddingProvider(
        "https://vision.example/v1", "vision-embedding-2026-01",
        "VISUAL_TEST_KEY", timeout=12, allow_network_upload=True,
    )
    vector = provider.describe(image)
    assert seen["url"] == "https://vision.example/v1/embeddings"
    assert seen["timeout"] == 12.0
    assert seen["headers"]["Authorization"] == "Bearer not-a-real-secret"
    assert seen["body"]["model"] == "vision-embedding-2026-01"
    assert seen["body"]["input"]["type"] == "image"
    assert seen["body"]["input"]["mime_type"] == "image/png"
    assert base64.b64decode(seen["body"]["input"]["data_base64"]) == b"fake-png-content"
    assert vector == [0.25, -0.5, 0.75]
    assert provider.last_request_id == "header-request-456"
    assert provider.last_response_model == "vision-embedding-2026-01"


def test_http_provider_requires_explicit_network_upload_opt_in():
    with pytest.raises(VisualDescriptorError, match="Network image upload is disabled"):
        HTTPVisualEmbeddingProvider(
            "https://vision.example/v1", "vision-model", allow_network_upload=False
        )


@pytest.mark.parametrize("endpoint", [
    "http://vision.example/v1",
    "ftp://vision.example/embeddings",
    "https://user:password@vision.example/v1",
    "https://vision.example/v1?token=secret",
])
def test_http_provider_rejects_unsafe_endpoint_forms(endpoint):
    with pytest.raises(VisualDescriptorError, match="endpoint|HTTPS"):
        HTTPVisualEmbeddingProvider(endpoint, "vision-model", allow_network_upload=True)


def test_http_provider_allows_local_loopback_http(tmp_path, monkeypatch):
    image = _image(tmp_path)
    monkeypatch.setattr(
        "studio.visual_descriptors._open_visual_embedding_request",
        lambda request, timeout: FakeResponse(b'{"data":[{"embedding":[1.0,0.0]}]}'),
    )
    provider = HTTPVisualEmbeddingProvider(
        "http://127.0.0.1:8188/v1", "local-vision", allow_network_upload=True
    )
    assert provider.describe(image) == [1.0, 0.0]
    assert provider.endpoint == "http://127.0.0.1:8188/v1/embeddings"


@pytest.mark.parametrize("timeout", [0, 121, float("nan"), float("inf"), True, "5"])
def test_http_provider_validates_timeout(timeout):
    with pytest.raises(VisualDescriptorError, match="timeout"):
        HTTPVisualEmbeddingProvider(
            "https://vision.example/v1", "vision-model",
            timeout=timeout, allow_network_upload=True,
        )


def test_http_provider_requires_configured_api_key_env(tmp_path, monkeypatch):
    image = _image(tmp_path)
    monkeypatch.delenv("VISUAL_MISSING_KEY", raising=False)
    provider = HTTPVisualEmbeddingProvider(
        "https://vision.example/v1", "vision-model", "VISUAL_MISSING_KEY",
        allow_network_upload=True,
    )
    with pytest.raises(VisualDescriptorError, match="environment variable is not set"):
        provider.describe(image)


def test_http_provider_rejects_oversized_image_before_request(tmp_path, monkeypatch):
    image = _image(tmp_path, b"x" * (8 * 1024 * 1024 + 1))
    called = []
    monkeypatch.setattr(
        "studio.visual_descriptors._open_visual_embedding_request",
        lambda request, timeout: called.append(True),
    )
    provider = HTTPVisualEmbeddingProvider(
        "https://vision.example/v1", "vision-model", allow_network_upload=True
    )
    with pytest.raises(VisualDescriptorError, match="8 MiB"):
        provider.describe(image)
    assert called == []


def test_http_provider_bounds_response_size(tmp_path, monkeypatch):
    image = _image(tmp_path)
    monkeypatch.setattr(
        "studio.visual_descriptors._open_visual_embedding_request",
        lambda request, timeout: FakeResponse(b"x" * (4 * 1024 * 1024 + 1)),
    )
    provider = HTTPVisualEmbeddingProvider(
        "https://vision.example/v1", "vision-model", allow_network_upload=True
    )
    with pytest.raises(VisualDescriptorError, match="4 MiB"):
        provider.describe(image)


def test_http_provider_redacts_http_error_body_and_credentials(tmp_path, monkeypatch):
    image = _image(tmp_path)
    secret = "top-secret-provider-response"
    key = "top-secret-api-key"
    monkeypatch.setenv("VISUAL_TEST_KEY", key)

    def fail_request(request, timeout):
        raise urllib.error.HTTPError(
            request.full_url, 401, secret, {"x-request-id": "safe-id-123"},
            io.BytesIO(secret.encode("utf-8")),
        )

    monkeypatch.setattr("studio.visual_descriptors._open_visual_embedding_request", fail_request)
    provider = HTTPVisualEmbeddingProvider(
        "https://vision.example/v1", "vision-model", "VISUAL_TEST_KEY",
        allow_network_upload=True,
    )
    with pytest.raises(VisualDescriptorError) as error:
        provider.describe(image)
    message = str(error.value)
    assert "HTTP 401" in message
    assert "safe-id-123" in message
    assert secret not in message
    assert key not in message
    assert "vision.example" not in message


@pytest.mark.parametrize("payload", [
    b"not json",
    b'{"data":[]}',
    b'{"data":[{"embedding":[1.0,NaN]}]}',
    b'{"data":[{"embedding":[0,0]}]}',
])
def test_http_provider_rejects_malformed_or_invalid_vectors(tmp_path, monkeypatch, payload):
    image = _image(tmp_path)
    monkeypatch.setattr(
        "studio.visual_descriptors._open_visual_embedding_request",
        lambda request, timeout: FakeResponse(payload),
    )
    provider = HTTPVisualEmbeddingProvider(
        "https://vision.example/v1", "vision-model", allow_network_upload=True
    )
    with pytest.raises(VisualDescriptorError):
        provider.describe(image)


def test_embedding_cosine_distance_is_normalized():
    provider = HTTPVisualEmbeddingProvider(
        "https://vision.example/v1", "vision-model", allow_network_upload=True
    )
    assert provider.distance([1.0, 0.0], [1.0, 0.0]) == pytest.approx(0.0)
    assert provider.distance([1.0, 0.0], [-1.0, 0.0]) == pytest.approx(1.0)
    assert provider.distance([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.5)


def test_http_provider_redirects_are_rejected():
    from studio.visual_descriptors import _NoEmbeddingRedirectHandler

    handler = _NoEmbeddingRedirectHandler()
    request = urllib.request.Request("https://vision.example/v1/embeddings")
    with pytest.raises(VisualDescriptorError, match="redirects are disabled"):
        handler.redirect_request(
            request, None, 302, "Found", {}, "https://other.example/embeddings"
        )


def test_visual_embedding_cli_accepts_options_with_explicit_opt_in():
    from studio.cli import build_parser

    args = build_parser().parse_args([
        "quality-review-visual-create", "shot-123",
        "--provider", "http-embedding", "--endpoint", "https://vision.example/v1",
        "--model", "vision-model", "--timeout", "20", "--allow-network-upload",
    ])
    assert args.provider == "http-embedding"
    assert args.endpoint == "https://vision.example/v1"
    assert args.model == "vision-model"
    assert args.timeout == 20
    assert args.allow_network_upload is True
