"""Client kết nối Mô hình Ngôn ngữ Nhỏ (SLM <= 9B) qua Ollama hoặc OpenAI-compatible API.

Mặc định sử dụng Qwen2.5-7B-Instruct (7.6B <= 9B) chạy cục bộ qua Ollama (http://localhost:11434).
Cấu hình qua biến môi trường trong .env:
  SLM_PROVIDER=ollama          # ollama | openai
  SLM_BASE_URL=http://localhost:11434
  SLM_MODEL=qwen2.5:7b         # hoặc qwen2.5:3b, gemma2:9b
  SLM_API_KEY=                 # nếu dùng OpenAI-compatible endpoint
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

PREFERRED_SLM_MODELS = (
    "qwen2.5:7b",
    "qwen2.5:7b-instruct",
    "qwen2.5:3b",
    "gemma2:9b",
    "gemma2:2b",
    "llama3.1:8b",
    "llama3.2:3b",
)


class SLMClient:
    def __init__(
        self,
        provider: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        api_key: str | None = None,
    ):
        self.provider = (provider or os.getenv("SLM_PROVIDER", "ollama")).strip().lower()
        raw_url = (base_url or os.getenv("SLM_BASE_URL", "http://127.0.0.1:11434")).rstrip("/")
        self.base_url = raw_url.replace("://localhost:", "://127.0.0.1:")
        self.model = (model or os.getenv("SLM_MODEL", "qwen2.5:7b")).strip()
        self.api_key = (api_key or os.getenv("SLM_API_KEY", "")).strip()
        self._health_cache: tuple[float, dict[str, Any]] | None = None

    def health(self, timeout: float = 1.2, force: bool = False) -> dict[str, Any]:
        """Kiểm tra nhanh trạng thái server SLM và danh sách model đã tải (cache 15 giây)."""
        now = time.monotonic()
        if not force and self._health_cache and (now - self._health_cache[0]) < 15.0:
            return self._health_cache[1]
        res = self._probe_health(timeout=timeout)
        self._health_cache = (now, res)
        return res

    def _probe_health(self, timeout: float = 1.2) -> dict[str, Any]:
        if self.provider == "ollama":
            try:
                r = httpx.get(f"{self.base_url}/api/tags", timeout=timeout)
                if r.status_code == 200:
                    models = [m.get("name", "") for m in r.json().get("models", [])]
                    active_model = self.model
                    if models and active_model not in models:
                        # Tự chọn model <= 9B ưu tiên nếu user tải tag hơi khác (vd qwen2.5:7b-instruct-q4_K_M)
                        matched = next((m for m in models if m.startswith(self.model.split(":")[0])), None)
                        if not matched:
                            matched = next((m for p in PREFERRED_SLM_MODELS for m in models if m.startswith(p.split(":")[0])), models[0])
                        active_model = matched
                    return {
                        "available": bool(models),
                        "server_up": True,
                        "provider": "ollama",
                        "model": active_model,
                        "configured_model": self.model,
                        "installed_models": models,
                        "base_url": self.base_url,
                        "note": (
                            f"Sẵn sàng ({active_model})"
                            if models
                            else "Ollama đang chạy nhưng chưa tải model (chạy: ollama pull qwen2.5:7b)"
                        ),
                    }
            except Exception:
                pass
            return {
                "available": False,
                "server_up": False,
                "provider": "ollama",
                "model": self.model,
                "installed_models": [],
                "base_url": self.base_url,
                "note": "Chưa kết nối được Ollama (cài Ollama + chạy: ollama pull qwen2.5:7b). Hệ thống tự dùng chế độ suy luận đồ thị có cấu trúc.",
            }

        # OpenAI-compatible endpoint (vLLM / LM Studio / Colab ngrok)
        try:
            headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
            r = httpx.get(f"{self.base_url}/v1/models", headers=headers, timeout=timeout)
            if r.status_code == 200:
                models = [m.get("id", "") for m in r.json().get("data", [])]
                return {
                    "available": True,
                    "server_up": True,
                    "provider": "openai",
                    "model": self.model,
                    "installed_models": models,
                    "base_url": self.base_url,
                    "note": f"Sẵn sàng ({self.model})",
                }
        except Exception:
            pass
        return {
            "available": False,
            "server_up": False,
            "provider": self.provider,
            "model": self.model,
            "installed_models": [],
            "base_url": self.base_url,
            "note": "Endpoint SLM không phản hồi; đang dùng chế độ suy luận đồ thị có cấu trúc.",
        }

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        json_mode: bool = False,
        timeout: float = 120.0,
        max_tokens: int = 420,
        num_ctx: int = 4096,
    ) -> str | None:
        """Gọi SLM sinh văn bản (hoặc JSON). Trả về None nếu server SLM chưa sẵn sàng."""
        status = self.health(timeout=1.5)
        if not status["available"]:
            return None
        model_name = status["model"]

        if self.provider == "ollama":
            payload: dict[str, Any] = {
                "model": model_name,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "stream": False,
                "keep_alive": "15m",
                "options": {
                    "temperature": temperature,
                    "repeat_penalty": 1.15,
                    "num_ctx": num_ctx,
                    "num_predict": max_tokens,
                },
            }
            if json_mode:
                payload["format"] = "json"
            for attempt in range(2):
                try:
                    r = httpx.post(f"{self.base_url}/api/chat", json=payload, timeout=timeout)
                    r.raise_for_status()
                    text = (r.json().get("message") or {}).get("content", "").strip()
                    if text:
                        return text
                except Exception:
                    if attempt == 0:
                        time.sleep(1.0)
            return None

        # OpenAI-compatible API
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "model": model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        try:
            r = httpx.post(f"{self.base_url}/v1/chat/completions", headers=headers, json=payload, timeout=timeout)
            r.raise_for_status()
            choices = r.json().get("choices") or []
            if choices:
                return (choices[0].get("message") or {}).get("content", "").strip()
        except Exception:
            return None
        return None

    def warmup(self, timeout: float = 60.0) -> bool:
        """Nạp sẵn model vào RAM/VRAM để tránh độ trễ cold-load ở truy vấn đầu tiên."""
        status = self.health(timeout=1.5)
        if not status["available"]:
            return False
        if self.provider == "ollama":
            try:
                payload = {
                    "model": status["model"],
                    "messages": [{"role": "user", "content": "OK"}],
                    "stream": False,
                    "keep_alive": "15m",
                    "options": {"num_predict": 1, "num_ctx": 4096},
                }
                r = httpx.post(f"{self.base_url}/api/chat", json=payload, timeout=timeout)
                return r.status_code == 200
            except Exception:
                return False
        return True

    def generate_json(self, system_prompt: str, user_prompt: str, timeout: float = 45.0) -> dict | None:
        raw = self.generate(system_prompt, user_prompt, temperature=0.0, json_mode=True, timeout=timeout)
        if not raw:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            # Thử bóc khối JSON nếu model bọc markdown
            start, end = raw.find("{"), raw.rfind("}")
            if start != -1 and end > start:
                try:
                    return json.loads(raw[start : end + 1])
                except json.JSONDecodeError:
                    return None
        return None
