import base64
import io
import json
import urllib.error
import urllib.request

import pytest

Image = pytest.importorskip("PIL.Image")

from studio.visual_descriptors import ColorLayoutDescriptor, VisualDescriptorError
from studio.visual_embedding_provider import (
    HTTPVisualEmbeddingProvider, _NoRedirectHandler, _cosine_distance,
    build_visual_embedding_provider,
)
from studio.cli import build_parser


class FakeResponse:
    def __init__(self, payload, content_type="application/json"):
        self.payload = payload
        self.headers = {"Content-Type": content_type}

    def read(self, limit):
        return self.payload[:limit]

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeOpener:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.request = None
        self.timeout = None

    def open(self, request, timeout):
        self.request = request
        self.timeout = timeout
        if self.error:
            raise self.error
        return self.response


def _image(tmp_path):
    path = tmp_path / "reference.png"
    Image.new("RGB", (32, 24), (40, 80, 120)).save(path)
    return path


def test_http_embedding_provider_sends_bounded_authenticated_json(tmp_path, monkeypatch):
    path = _image(tmp_path)
    payload = json.dumps({
        "model": "vision-embed-v1",
        "version": "2026-12",
        "embedding": [0.1, -0.2, 0.3],
    }).encode("utf-8")
    opener = FakeOpener(FakeResponse(payload))
    monkeypatch.setattr(urllib.request, "build_opener", lambda *args: opener)
    monkeypatch.setenv("TEST_VISUAL_TOKEN", "secret-token")
    provider = HTTPVisualEmbeddingProvider(
        "https://vision.example/api/embed", "vision-embed-v1",
        api_key_env="TEST_VISUAL_TOKEN", timeout_seconds=12,
    )

    vector = provider.describe(path)

    request_payload = json.loads(opener.request.data.decode("utf-8"))
    assert vector == [0.1, -0.2, 0.3]
    assert request_payload["model"] == "vision-embed-v1"
    assert base64.b64decode(request_payload["input"]["image_base64"]).startswith(b"\x89PNG")
    assert request_payload["input"]["mime_type"] == "image/png"
    assert opener.request.get_header("Authorization") == "Bearer secret-token"
    assert opener.timeout == 12
    assert provider.version == "2026-12"


def test_http_embedding_provider_accepts_openai_style_data_shape(tmp_path, monkeypatch):
    path = _image(tmp_path)
    payload = json.dumps({"data": [{"embedding": [0.4, 0.5]}]}).encode("utf-8")
    opener = FakeOpener(FakeResponse(payload))
    monkeypatch.setattr(urllib.request, "build_opener", lambda *args: opener)
    provider = HTTPVisualEmbeddingProvider(
        "https://vision.example/embed", "model-v1"
    )
    assert provider.describe(path) == [0.4, 0.5]


def test_http_embedding_provider_response_limit_is_enforced(tmp_path, monkeypatch):
    path = _image(tmp_path)
    opener = FakeOpener(FakeResponse(b'{"embedding":"' + b"x" * 256 + b'"}'))
    monkeypatch.setattr(urllib.request, "build_opener", lambda *args: opener)
    provider = HTTPVisualEmbeddingProvider(
        "https://vision.example/embed", "model-v1", max_response_bytes=64
    )
    with pytest.raises(VisualDescriptorError, match="response exceeds"):
        provider.describe(path)


def test_http_embedding_provider_redacts_http_error_body(tmp_path, monkeypatch):
    path = _image(tmp_path)
    error = urllib.error.HTTPError(
        "https://vision.example/embed", 500, "failed", {}, io.BytesIO(b"secret response")
    )
    opener = FakeOpener(error=error)
    monkeypatch.setattr(urllib.request, "build_opener", lambda *args: opener)
    provider = HTTPVisualEmbeddingProvider(
        "https://vision.example/embed", "model-v1"
    )
    with pytest.raises(VisualDescriptorError, match="HTTP 500") as caught:
        provider.describe(path)
    assert "secret response" not in str(caught.value)
    assert "vision.example" not in str(caught.value)


def test_http_embedding_provider_rejects_non_json_and_wrong_model(tmp_path, monkeypatch):
    path = _image(tmp_path)
    opener = FakeOpener(FakeResponse(b'{"embedding":[0.1]}', "text/plain"))
    monkeypatch.setattr(urllib.request, "build_opener", lambda *args: opener)
    provider = HTTPVisualEmbeddingProvider("https://vision.example/embed", "model-v1")
    with pytest.raises(VisualDescriptorError, match="non-JSON"):
        provider.describe(path)

    opener.response = FakeResponse(json.dumps({
        "model": "unexpected", "embedding": [0.1]
    }).encode("utf-8"))
    with pytest.raises(VisualDescriptorError, match="unexpected model"):
        provider.describe(path)


def test_http_embedding_provider_requires_configured_key_before_network(tmp_path, monkeypatch):
    path = _image(tmp_path)
    opener = FakeOpener(FakeResponse(b'{"embedding":[0.1]}'))
    monkeypatch.setattr(urllib.request, "build_opener", lambda *args: opener)
    monkeypatch.delenv("MISSING_VISUAL_TOKEN", raising=False)
    provider = HTTPVisualEmbeddingProvider(
        "https://vision.example/embed", "model-v1", api_key_env="MISSING_VISUAL_TOKEN"
    )
    with pytest.raises(VisualDescriptorError, match="environment variable"):
        provider.describe(path)
    assert opener.request is None


@pytest.mark.parametrize("endpoint", [
    "http://vision.example/embed",
    "https://user:pass@vision.example/embed",
    "https://vision.example/embed?token=secret",
    "https://vision.example/embed#fragment",
    "file:///tmp/embedding",
    "https://vision.example:bad/embed",
])
def test_http_embedding_endpoint_validation(endpoint):
    with pytest.raises(VisualDescriptorError):
        HTTPVisualEmbeddingProvider(endpoint, "model-v1")


def test_http_embedding_provider_allows_http_only_with_explicit_opt_in():
    with pytest.raises(VisualDescriptorError, match="allow_http"):
        HTTPVisualEmbeddingProvider("http://127.0.0.1:8000/embed", "model-v1")
    provider = HTTPVisualEmbeddingProvider(
        "http://127.0.0.1:8000/embed", "model-v1", allow_http=True
    )
    assert provider.endpoint.startswith("http://127.0.0.1")


def test_http_embedding_redirects_are_rejected():
    handler = _NoRedirectHandler()
    with pytest.raises(VisualDescriptorError, match="redirects are disabled"):
        handler.redirect_request(None, None, 302, "Found", {}, "https://other.example/")


def test_cosine_distance_is_normalized_and_rejects_zero_vectors():
    assert _cosine_distance([1.0, 0.0], [1.0, 0.0]) == pytest.approx(0.0)
    assert _cosine_distance([1.0, 0.0], [-1.0, 0.0]) == pytest.approx(1.0)
    assert _cosine_distance([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.5)
    with pytest.raises(VisualDescriptorError, match="zero-length"):
        _cosine_distance([0.0, 0.0], [1.0, 0.0])


def test_visual_embedding_factory_defaults_to_builtin_and_checks_config():
    assert isinstance(build_visual_embedding_provider({}), ColorLayoutDescriptor)
    assert isinstance(build_visual_embedding_provider({
        "visual_embedding": {"provider": "builtin"}
    }), ColorLayoutDescriptor)
    with pytest.raises(VisualDescriptorError, match="configuration must be an object"):
        build_visual_embedding_provider({"visual_embedding": []})
    with pytest.raises(VisualDescriptorError, match="must be builtin or http-json"):
        build_visual_embedding_provider({"visual_embedding": {"provider": "unknown"}})


def test_visual_embedding_health_check_never_calls_network(monkeypatch):
    provider = HTTPVisualEmbeddingProvider(
        "https://vision.example/embed", "model-v1"
    )
    result = provider.health_check()
    assert result["network_tested"] is False
    assert result["api_key_configured"] is True


def test_visual_embedding_cli_check_command_is_available():
    args = build_parser().parse_args(["visual-embedding-check"])
    assert args.command == "visual-embedding-check"


def test_http_embedding_provider_rejects_oversized_image_before_network(tmp_path, monkeypatch):
    path = _image(tmp_path)
    opener = FakeOpener(FakeResponse(b'{"embedding":[0.1]}'))
    monkeypatch.setattr(urllib.request, "build_opener", lambda *args: opener)
    provider = HTTPVisualEmbeddingProvider(
        "https://vision.example/embed", "model-v1", max_image_bytes=10
    )
    with pytest.raises(VisualDescriptorError, match="byte limit"):
        provider.describe(path)
    assert opener.request is None


def test_http_embedding_provider_rejects_invalid_image_signature(tmp_path, monkeypatch):
    path = tmp_path / "invalid.png"
    path.write_bytes(b"not an image")
    opener = FakeOpener(FakeResponse(b'{"embedding":[0.1]}'))
    monkeypatch.setattr(urllib.request, "build_opener", lambda *args: opener)
    provider = HTTPVisualEmbeddingProvider("https://vision.example/embed", "model-v1")
    with pytest.raises(VisualDescriptorError, match="valid PNG"):
        provider.describe(path)
    assert opener.request is None


def test_http_embedding_provider_maps_timeout_without_leaking_endpoint(tmp_path, monkeypatch):
    path = _image(tmp_path)
    opener = FakeOpener(error=urllib.error.URLError(TimeoutError("secret endpoint detail")))
    monkeypatch.setattr(urllib.request, "build_opener", lambda *args: opener)
    provider = HTTPVisualEmbeddingProvider("https://private.example/embed", "model-v1")
    with pytest.raises(VisualDescriptorError, match="timed out") as caught:
        provider.describe(path)
    assert "private.example" not in str(caught.value)
    assert "secret endpoint detail" not in str(caught.value)


def test_http_embedding_provider_rejects_malformed_json_and_invalid_vectors(tmp_path, monkeypatch):
    path = _image(tmp_path)
    opener = FakeOpener(FakeResponse(b"{not-json"))
    monkeypatch.setattr(urllib.request, "build_opener", lambda *args: opener)
    provider = HTTPVisualEmbeddingProvider("https://vision.example/embed", "model-v1")
    with pytest.raises(VisualDescriptorError, match="invalid JSON"):
        provider.describe(path)

    opener.response = FakeResponse(b'{"embedding":[NaN]}')
    with pytest.raises(VisualDescriptorError, match="finite"):
        provider.describe(path)


def test_visual_embedding_factory_builds_http_provider_without_network():
    provider = build_visual_embedding_provider({
        "visual_embedding": {
            "provider": "http-json",
            "endpoint": "https://vision.example/embed",
            "model": "model-v1",
            "timeout_seconds": 10,
        }
    })
    assert isinstance(provider, HTTPVisualEmbeddingProvider)
    assert provider.health_check()["network_tested"] is False


def test_http_embedding_provider_never_sends_api_key_over_plain_http():
    with pytest.raises(VisualDescriptorError, match="must not use API-key"):
        HTTPVisualEmbeddingProvider(
            "http://127.0.0.1:8000/embed", "model-v1",
            api_key_env="VISUAL_TOKEN", allow_http=True,
        )


def test_builtin_visual_embedding_health_check_is_offline():
    provider = build_visual_embedding_provider({})
    result = provider.health_check()
    assert result["provider"] == "builtin-color-layout"
    assert result["network_tested"] is False
