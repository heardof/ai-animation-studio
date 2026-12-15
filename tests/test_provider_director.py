import os
from pathlib import Path
import pytest
from studio.core import Studio
from studio.providers import OpenAICompatibleProvider, ProviderError, build_provider
from studio.director import DirectorRunner

class FakeProvider:
    def __init__(self): self.calls=[]
    def generate(self, messages, config=None):
        self.calls.append(messages)
        return "## 交付\n这是测试模型生成的岗位成果。"
    def health_check(self): return {"ok": True}

def test_provider_requires_api_key(monkeypatch):
    monkeypatch.delenv("TEST_LLM_KEY", raising=False)
    p=OpenAICompatibleProvider("http://localhost:9999/v1","test","TEST_LLM_KEY")
    with pytest.raises(ProviderError): p.generate([{"role":"user","content":"hi"}])

def test_build_provider_requires_configuration():
    with pytest.raises(ProviderError): build_provider({"llm":{"provider":"none"}})

def test_director_pipeline_writes_handoffs(tmp_path, monkeypatch):
    import studio.director as director_module
    s=Studio(tmp_path)
    s.initialize()
    project=s.create_project("测试短片")
    fake=FakeProvider()
    monkeypatch.setattr(director_module, "build_provider", lambda cfg: fake)
    report=DirectorRunner(s).run(project["id"], "制作一段 10 秒的手绘动画")
    assert report["completed_roles"] == 7
    assert len(fake.calls) == 7
    assert Path(tmp_path, "projects", project["id"], "deliverables", "HANDOFF-REPORT.json").is_file()
    assert all(x["status"] == "COMPLETED" for x in report["pipeline"])

def test_director_stops_when_project_paused(tmp_path, monkeypatch):
    import studio.director as director_module
    s=Studio(tmp_path); s.initialize(); project=s.create_project("暂停测试")
    s.set_project_status(project["id"], "PAUSED")
    monkeypatch.setattr(director_module, "build_provider", lambda cfg: FakeProvider())
    with pytest.raises(PermissionError): DirectorRunner(s).run(project["id"], "test")



def test_openai_compatible_provider_uses_authenticated_redirect_guard(monkeypatch):
    import json

    monkeypatch.setenv("TEST_LLM_KEY", "not-a-real-secret")
    seen = {}

    class FakeResponse:
        headers = {"x-request-id": "llm-request-123"}

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def read(self, size=-1):
            return json.dumps({
                "choices": [{"message": {"content": "  generated response  "}}]
            }).encode("utf-8")

    def fake_open(request, timeout):
        seen["url"] = request.full_url
        seen["timeout"] = timeout
        seen["authorization"] = request.get_header("Authorization")
        return FakeResponse()

    monkeypatch.setattr("studio.providers._open_llm_provider_request", fake_open)
    provider = OpenAICompatibleProvider(
        "https://llm.example/v1", "test-model", "TEST_LLM_KEY", timeout=23
    )

    assert provider.generate([{"role": "user", "content": "hello"}]) == "generated response"
    assert seen == {
        "url": "https://llm.example/v1/chat/completions",
        "timeout": 23,
        "authorization": "Bearer not-a-real-secret",
    }


def test_llm_provider_redirect_handler_rejects_redirect():
    from studio.providers import _NoProviderRedirectHandler

    handler = _NoProviderRedirectHandler()
    with pytest.raises(ProviderError, match="Authenticated Provider API redirects are disabled"):
        handler.redirect_request(
            None, None, 307, "Temporary Redirect", {},
            "https://attacker.example/collect",
        )



def test_llm_provider_rejects_oversized_response(monkeypatch):
    monkeypatch.setenv("TEST_LLM_KEY", "test-key")

    class OversizedResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def read(self, size=-1):
            assert size == 4 * 1024 * 1024 + 1
            return b"x" * size

    monkeypatch.setattr(
        "studio.providers._open_llm_provider_request",
        lambda request, timeout: OversizedResponse(),
    )
    provider = OpenAICompatibleProvider(
        "https://llm.example/v1", "test-model", "TEST_LLM_KEY"
    )
    with pytest.raises(ProviderError, match="4 MiB"):
        provider.generate([{"role": "user", "content": "hello"}])


@pytest.mark.parametrize("timeout", [0, -1, 601, float("inf"), float("nan"), 10 ** 1000, True, "30"])
def test_llm_provider_rejects_invalid_timeout(monkeypatch, timeout):
    monkeypatch.setenv("TEST_LLM_KEY", "test-key")
    provider = OpenAICompatibleProvider(
        "https://llm.example/v1", "test-model", "TEST_LLM_KEY", timeout=timeout
    )
    with pytest.raises(ProviderError, match="timeout_seconds"):
        provider.generate([{"role": "user", "content": "hello"}])


def test_build_provider_rejects_invalid_timeout():
    with pytest.raises(ProviderError, match="timeout_seconds"):
        build_provider({
            "llm": {
                "provider": "openai-compatible",
                "base_url": "https://llm.example/v1",
                "model": "test-model",
                "timeout_seconds": 0,
            }
        })


def test_llm_provider_sanitizes_http_error_body(monkeypatch):
    import io
    import urllib.error

    monkeypatch.setenv("TEST_LLM_KEY", "test-key")
    error = urllib.error.HTTPError(
        "https://llm.example/v1/chat/completions",
        500,
        "Internal Server Error",
        {"x-request-id": "request-123"},
        io.BytesIO(b'{"secret":"do-not-log"}'),
    )

    def fail_request(request, timeout):
        raise error

    monkeypatch.setattr(
        "studio.providers._open_llm_provider_request", fail_request
    )
    provider = OpenAICompatibleProvider(
        "https://llm.example/v1", "test-model", "TEST_LLM_KEY"
    )
    with pytest.raises(ProviderError) as caught:
        provider.generate([{"role": "user", "content": "hello"}])
    assert str(caught.value) == "Provider returned HTTP 500 (request id: request-123)"
    assert "do-not-log" not in str(caught.value)
    assert "llm.example" not in str(caught.value)


def test_llm_provider_rejects_invalid_response_structure(monkeypatch):
    import json

    monkeypatch.setenv("TEST_LLM_KEY", "test-key")

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def read(self, size=-1):
            return json.dumps({"choices": []}).encode("utf-8")

    monkeypatch.setattr(
        "studio.providers._open_llm_provider_request",
        lambda request, timeout: FakeResponse(),
    )
    provider = OpenAICompatibleProvider(
        "https://llm.example/v1", "test-model", "TEST_LLM_KEY"
    )
    with pytest.raises(ProviderError, match="non-empty choices array"):
        provider.generate([{"role": "user", "content": "hello"}])


def test_llm_provider_sanitizes_connection_errors(monkeypatch):
    import urllib.error

    monkeypatch.setenv("TEST_LLM_KEY", "test-key")

    def fail_request(request, timeout):
        raise urllib.error.URLError("https://user:password@private-host/secret")

    monkeypatch.setattr(
        "studio.providers._open_llm_provider_request", fail_request
    )
    provider = OpenAICompatibleProvider(
        "https://llm.example/v1", "test-model", "TEST_LLM_KEY"
    )
    with pytest.raises(ProviderError) as caught:
        provider.generate([{"role": "user", "content": "hello"}])
    assert str(caught.value) == "Provider connection failed"
    assert "password" not in str(caught.value)
    assert "private-host" not in str(caught.value)
