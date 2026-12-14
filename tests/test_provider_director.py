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
