import base64
import json
from pathlib import Path
import urllib.request

from studio.providers import (
    OpenAICompatibleImageProvider,
    ProviderError,
    build_image_provider,
)


PNG = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\x0dIHDR" + (1).to_bytes(4, "big") * 2


class FakeResponse:
    headers = {"x-request-id": "request-test-123"}

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self, size=-1):
        return json.dumps({
            "model": "test-image-model",
            "data": [{
                "b64_json": base64.b64encode(PNG).decode("ascii"),
                "revised_prompt": "keep the same character design",
            }],
        }).encode("utf-8")


def test_openai_compatible_image_provider_sends_two_references_and_decodes_result(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("TEST_IMAGE_PROVIDER_KEY", "not-a-real-secret")
    first = tmp_path / "first.png"
    second = tmp_path / "second.png"
    first.write_bytes(PNG)
    second.write_bytes(PNG)
    seen = {}

    def fake_urlopen(request, timeout):
        seen["url"] = request.full_url
        seen["timeout"] = timeout
        seen["body"] = request.data
        seen["headers"] = request.headers
        return FakeResponse()

    monkeypatch.setattr("studio.providers._open_image_provider_request", fake_urlopen)
    provider = OpenAICompatibleImageProvider(
        "https://images.example/v1", "test-image-model", "TEST_IMAGE_PROVIDER_KEY"
    )
    result = provider.generate_image(
        "Make the missing motion pose", [first, second], {"size": "1024x1024"}
    )

    assert seen["url"] == "https://images.example/v1/images/edits"
    assert seen["timeout"] == 180
    assert seen["body"].count(b'filename="first.png"') == 1
    assert seen["body"].count(b'filename="second.png"') == 1
    assert b"Make the missing motion pose" in seen["body"]
    assert result.data == PNG
    assert result.mime_type == "image/png"
    assert result.model == "test-image-model"
    assert result.request_id == "request-test-123"
    assert result.revised_prompt == "keep the same character design"


def test_image_provider_requires_configuration_and_api_key(tmp_path, monkeypatch):
    try:
        build_image_provider({"image_generation": {"provider": "none"}})
        assert False, "expected a missing-provider error"
    except ProviderError as exc:
        assert "No supported image provider" in str(exc)

    monkeypatch.delenv("MISSING_IMAGE_KEY", raising=False)
    provider = OpenAICompatibleImageProvider(
        "http://127.0.0.1:8188/v1", "local-model", "MISSING_IMAGE_KEY"
    )
    reference = tmp_path / "reference.png"
    reference.write_bytes(PNG)
    try:
        provider.generate_image("prompt", [reference])
        assert False, "expected key validation before the request"
    except ProviderError as exc:
        assert "MISSING_IMAGE_KEY" in str(exc)


def test_image_url_download_requires_explicit_host_allowlist(tmp_path, monkeypatch):
    import json
    import urllib.request

    first = tmp_path / "first.png"
    first.write_bytes(PNG)
    monkeypatch.setenv("TEST_IMAGE_PROVIDER_KEY", "test-key")

    class UrlResponse(FakeResponse):
        def read(self, size=-1):
            return json.dumps({
                "data": [{"url": "https://untrusted.example/generated.png"}]
            }).encode("utf-8")

    monkeypatch.setattr("studio.providers._open_image_provider_request", lambda request, timeout: UrlResponse())
    provider = OpenAICompatibleImageProvider(
        "https://images.example/v1", "test-image-model", "TEST_IMAGE_PROVIDER_KEY"
    )
    try:
        provider.generate_image("prompt", [first])
        assert False, "untrusted download URL must be rejected"
    except ProviderError as exc:
        assert "not allow-listed" in str(exc)


def test_allowlisted_external_image_host_never_receives_provider_api_key(tmp_path, monkeypatch):
    first = tmp_path / "first.png"
    first.write_bytes(PNG)
    monkeypatch.setenv("TEST_IMAGE_PROVIDER_KEY", "secret-test-key")
    seen = {}

    class UrlPayload(FakeResponse):
        def read(self, size=-1):
            return json.dumps({
                "data": [{"url": "https://cdn.example/generated.png"}]
            }).encode("utf-8")

    class DownloadResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def geturl(self):
            return "https://cdn.example/generated.png"

        def read(self, size=-1):
            return PNG

    class FakeOpener:
        def open(self, request, timeout):
            seen["download_request"] = request
            seen["timeout"] = timeout
            return DownloadResponse()

    monkeypatch.setattr("studio.providers._open_image_provider_request", lambda request, timeout: UrlPayload())
    monkeypatch.setattr(urllib.request, "build_opener", lambda handler: FakeOpener())
    provider = OpenAICompatibleImageProvider(
        "https://images.example/v1", "test-image-model", "TEST_IMAGE_PROVIDER_KEY"
    )
    result = provider.generate_image(
        "prompt", [first], {"allowed_download_hosts": ["cdn.example"]}
    )

    assert result.data == PNG
    assert seen["download_request"].get_header("Authorization") is None
    assert seen["timeout"] == 180



def test_image_provider_api_redirects_are_rejected_before_following():
    from studio.providers import _NoProviderRedirectHandler

    handler = _NoProviderRedirectHandler()
    try:
        handler.redirect_request(
            None, None, 307, "Temporary Redirect", {},
            "https://attacker.example/collect",
        )
        assert False, "Provider API redirects must never be followed"
    except ProviderError as exc:
        assert "redirects are disabled" in str(exc)


def test_download_redirect_strips_credentials_when_origin_changes():
    from studio.providers import _AllowedHostRedirectHandler

    handler = _AllowedHostRedirectHandler({"cdn.example"})
    request = urllib.request.Request(
        "https://images.example/generated.png",
        headers={"Authorization": "Bearer secret", "Cookie": "session=secret"},
    )
    redirected = handler.redirect_request(
        request, None, 302, "Found", {}, "https://cdn.example/generated.png"
    )
    assert redirected.full_url == "https://cdn.example/generated.png"
    assert redirected.get_header("Authorization") is None
    assert redirected.get_header("Cookie") is None


def test_download_redirect_rejects_url_with_embedded_credentials():
    from studio.providers import _AllowedHostRedirectHandler

    handler = _AllowedHostRedirectHandler({"cdn.example"})
    request = urllib.request.Request("https://images.example/generated.png")
    try:
        handler.redirect_request(
            request, None, 302, "Found", {},
            "https://user:password@cdn.example/generated.png",
        )
        assert False, "redirect URLs containing credentials must be rejected"
    except ProviderError as exc:
        assert "credentials" in str(exc)


def test_image_provider_accepts_two_keyframes_plus_four_shot_references(tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_IMAGE_PROVIDER_KEY", "not-a-real-secret")
    images = []
    for index in range(6):
        path = tmp_path / ("input-%d.png" % index)
        path.write_bytes(PNG)
        images.append(path)
    seen = {}

    def fake_urlopen(request, timeout):
        seen["body"] = request.data
        return FakeResponse()

    monkeypatch.setattr("studio.providers._open_image_provider_request", fake_urlopen)
    provider = OpenAICompatibleImageProvider(
        "https://images.example/v1", "test-image-model", "TEST_IMAGE_PROVIDER_KEY"
    )
    provider.generate_image("Use all approved references", images)
    for path in images:
        assert seen["body"].count(('filename="%s"' % path.name).encode("ascii")) == 1


def test_image_provider_rejects_seventh_image_input(tmp_path):
    images = []
    for index in range(7):
        path = tmp_path / ("input-%d.png" % index)
        path.write_bytes(PNG)
        images.append(path)
    try:
        OpenAICompatibleImageProvider._multipart({"model": "test"}, "image[]", images)
        assert False, "seventh image input must be rejected"
    except ProviderError as exc:
        assert "At most six" in str(exc)


def test_image_provider_detects_mime_from_bytes_not_filename(tmp_path):
    source = tmp_path / "misleading.jpg"
    source.write_bytes(PNG)
    body, _ = OpenAICompatibleImageProvider._multipart({"model": "test"}, "image[]", [source])
    assert b"Content-Type: image/png" in body


def test_image_provider_rejects_invalid_reference_file_signature(tmp_path):
    source = tmp_path / "fake.png"
    source.write_bytes(b"not actually an image")
    try:
        OpenAICompatibleImageProvider._multipart({"model": "test"}, "image[]", [source])
        assert False, "invalid image content must be rejected"
    except ProviderError as exc:
        assert "unsupported or invalid image payload" in str(exc)
