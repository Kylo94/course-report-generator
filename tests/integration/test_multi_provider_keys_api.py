"""P6 多厂商 API Key 隔离集成测试。"""
from __future__ import annotations

from pathlib import Path

import pytest

from backend import config
from backend.config import reset_settings_cache
from backend.utils import secret_store


@pytest.fixture(autouse=True)
def isolated_secrets(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(config, "_get_user_settings_path", lambda: tmp_path / "user_settings.json")
    monkeypatch.setattr(config, "_legacy_llm_path", lambda cfg_dir: tmp_path / "llm.yaml")
    monkeypatch.setattr(secret_store, "_KEY_FILE", tmp_path / ".llm_secret.key")
    monkeypatch.setattr(secret_store, "_ENC_FILE", tmp_path / ".llm_secret.enc")
    monkeypatch.setattr(secret_store, "_keyring_module", lambda: None)
    reset_settings_cache()
    yield
    reset_settings_cache()


@pytest.mark.asyncio
class TestMultiProviderKeys:
    async def test_keys_are_isolated_per_provider(self, api_client):
        await api_client.put("/api/settings", json={
            "llm_provider": "deepseek", "llm_api_key": "sk-deepseek-1111"
        })
        deepseek = (await api_client.get("/api/settings")).json()
        assert deepseek["api_key_configured"] is True
        assert deepseek["api_key_hint"] == "****1111"

        await api_client.put("/api/settings", json={
            "llm_provider": "minimax", "llm_api_key": "sk-minimax-2222"
        })
        minimax = (await api_client.get("/api/settings")).json()
        assert minimax["llm_provider"] == "minimax"
        assert minimax["api_key_hint"] == "****2222"

        await api_client.put("/api/settings", json={"llm_provider": "deepseek"})
        back = (await api_client.get("/api/settings")).json()
        assert back["api_key_hint"] == "****1111"
        assert back["api_key_status"]["deepseek"] is True
        assert back["api_key_status"]["minimax"] is True

    async def test_clear_one_provider_keeps_others(self, api_client):
        await api_client.put("/api/settings", json={
            "llm_provider": "qwen", "llm_api_key": "sk-qwen-3333"
        })
        await api_client.put("/api/settings", json={"llm_api_key": None})
        after = (await api_client.get("/api/settings")).json()
        assert after["api_key_configured"] is False
        assert after["api_key_status"]["qwen"] is False

        await api_client.put("/api/settings", json={"llm_provider": "deepseek"})
        other = (await api_client.get("/api/settings")).json()
        assert other["api_key_configured"] is False  # 未单独配置

    async def test_batch_keys(self, api_client):
        r = await api_client.put("/api/settings", json={
            "llm_api_keys": {
                "deepseek": "sk-d-4444",
                "minimax": "sk-m-5555",
            }
        })
        assert r.status_code == 200
        data = r.json()
        assert data["api_key_status"]["deepseek"] is True
        assert data["api_key_status"]["minimax"] is True
        assert data["api_key_status"]["openai"] is False

    async def test_reject_unknown_provider_key(self, api_client):
        r = await api_client.put("/api/settings", json={
            "llm_api_keys": {"unknown": "sk-x"}
        })
        assert r.status_code == 422


class TestLegacyKeyFallback:
    def test_legacy_single_key_is_fallback(self, tmp_path: Path, monkeypatch):
        monkeypatch.setattr(secret_store, "_KEY_FILE", tmp_path / ".llm_secret.key")
        monkeypatch.setattr(secret_store, "_ENC_FILE", tmp_path / ".llm_secret.enc")
        monkeypatch.setattr(secret_store, "_keyring_module", lambda: None)

        secret_store.save_secret("sk-legacy-9999")
        assert secret_store.load_secret() == "sk-legacy-9999"
        assert secret_store.load_secret("deepseek") == "sk-legacy-9999"

        secret_store.save_secret("sk-provider-8888", provider="deepseek")
        assert secret_store.load_secret("deepseek") == "sk-provider-8888"
        assert secret_store.load_secret() == "sk-legacy-9999"
        assert secret_store.secret_hint("deepseek") == "****8888"
