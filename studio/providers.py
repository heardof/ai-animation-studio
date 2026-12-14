from __future__ import annotations
import json, os, urllib.request, urllib.error
from dataclasses import dataclass
from typing import Protocol

class ProviderError(RuntimeError):
    pass

class LLMProvider(Protocol):
    def generate(self, messages: list[dict], config: dict | None = None) -> str: ...
    def health_check(self) -> dict: ...

@dataclass
class OpenAICompatibleProvider:
    base_url: str
    model: str
    api_key_env: str = "OPENAI_API_KEY"
    timeout: int = 90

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
        body = {"model": self.model, "messages": messages,
                "temperature": cfg.get("temperature", 0.4)}
        if cfg.get("max_tokens"):
            body["max_tokens"] = int(cfg["max_tokens"])
        req = urllib.request.Request(self.endpoint, data=json.dumps(body).encode("utf-8"),
                                     headers=self._headers(), method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            content = payload["choices"][0]["message"]["content"]
            if isinstance(content, list):
                content = "\n".join(x.get("text", "") for x in content if isinstance(x, dict))
            if not isinstance(content, str) or not content.strip():
                raise ProviderError("Provider returned empty assistant content")
            return content.strip()
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:2000]
            raise ProviderError(f"HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise ProviderError(f"Provider connection failed: {exc.reason}") from exc
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise ProviderError(f"Unexpected provider response: {exc}") from exc

def build_provider(config: dict) -> LLMProvider:
    llm = config.get("llm", {})
    provider = llm.get("provider", "none")
    if provider in ("openai-compatible", "openai_compatible"):
        if not llm.get("base_url") or not llm.get("model"):
            raise ProviderError("llm.base_url and llm.model must be configured")
        return OpenAICompatibleProvider(llm["base_url"], llm["model"],
                                        llm.get("api_key_env", "OPENAI_API_KEY"),
                                        int(llm.get("timeout_seconds", 90)))
    raise ProviderError("No supported LLM provider configured. Set llm.provider to 'openai-compatible'.")
