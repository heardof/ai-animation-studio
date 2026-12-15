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
