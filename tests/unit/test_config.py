"""测试配置模块。"""
from __future__ import annotations

from pathlib import Path

import pytest

import backend.config as config_module
from backend.config import (
    APP_VERSION,
    LLMConfig,
    LogoConfig,
    Settings,
    get_settings,
    reset_settings_cache,
)
from backend.utils import secret_store


class TestSettingsDefaults:
    """默认值测试。"""

    def test_default_app_meta(self) -> None:
        s = Settings()
        assert s.app.name == "课报工坊"
        assert s.app.version == APP_VERSION

    def test_default_logo(self) -> None:
        s = Settings()
        assert s.logo.enabled is False
        assert s.logo.position == "top-right"
        assert s.logo.size == "medium"

    def test_default_draft_interval(self) -> None:
        s = Settings()
        assert s.draft.auto_save_interval_seconds == 30

    def test_default_llm_provider(self) -> None:
        s = Settings()
        assert s.llm.provider == "deepseek"
        assert s.llm.timeout == 60
        assert s.llm.max_retries == 2
        assert "evaluation" in s.llm.temperature
        assert s.llm.temperature["evaluation"] == 0.9


class TestSettingsFromYaml:
    """从 YAML 加载配置。"""

    def test_load_partial_yaml(self, tmp_dir: Path) -> None:
        yaml_path = tmp_dir / "test.yaml"
        yaml_path.write_text(
            """
app:
  name: 测试
  version: 9.9.9
logo:
  enabled: true
  position: bottom-left
""",
            encoding="utf-8",
        )
        s = Settings.from_yaml(yaml_path)
        assert s.app.name == "测试"
        assert s.app.version == "9.9.9"
        assert s.logo.enabled is True
        assert s.logo.position == "bottom-left"
        # 未指定的字段保持默认
        assert s.logo.size == "medium"

    def test_load_empty_yaml(self, tmp_dir: Path) -> None:
        yaml_path = tmp_dir / "empty.yaml"
        yaml_path.write_text("", encoding="utf-8")
        s = Settings.from_yaml(yaml_path)
        # 全部使用默认值
        assert s.app.name == "课报工坊"

    def test_load_missing_file(self, tmp_dir: Path) -> None:
        s = Settings.from_yaml(tmp_dir / "nonexistent.yaml")
        # 文件不存在时返回默认值
        assert s.app.version == APP_VERSION


class TestGetSettingsSingleton:
    """get_settings 单例与缓存。"""

    def test_singleton_returns_same_instance(self) -> None:
        reset_settings_cache()
        a = get_settings()
        b = get_settings()
        assert a is b

    def test_reset_cache(self) -> None:
        reset_settings_cache()
        a = get_settings()
        reset_settings_cache()
        b = get_settings()
        # 重置后应该是新对象
        assert a is not b


class TestEnvOverride:
    """环境变量覆盖。"""

    def test_env_prefix_override(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CRG_APP__NAME", "环境变量覆盖名")
        reset_settings_cache()
        s = get_settings()
        assert s.app.name == "环境变量覆盖名"
        reset_settings_cache()


class TestLLMConfig:
    """LLMConfig 单独测试。"""

    def test_default_temperature_values(self) -> None:
        c = LLMConfig()
        assert 0.0 <= c.temperature["evaluation"] <= 1.0
        assert c.temperature["knowledge_points"] <= 0.5

    def test_logo_config_validation(self) -> None:
        c = LogoConfig()
        assert c.size in ("small", "medium", "large")


class TestUserSettings:
    def test_collect_data_never_contains_api_key(self) -> None:
        s = Settings()
        s.llm.api_key = "sk-should-not-be-saved"
        s.report.default_template = "academic"

        data = config_module._collect_user_data(s)

        assert data["default_template_id"] == "academic"
        assert "llm_api_key" not in data
        assert "sk-should-not-be-saved" not in str(data)

    def test_apply_llm_and_template_settings(self) -> None:
        s = Settings()
        config_module.apply_user_settings(s, {
            "default_template_id": "cartoon",
            "llm_provider": "openai",
            "llm_default_model": "gpt-4o-mini",
            "llm_thinking_enabled": True,
            "llm_temperature": {"evaluation": 0.7},
        })
        assert s.report.default_template == "cartoon"
        assert s.llm.provider == "openai"
        assert s.llm.default_model == "gpt-4o-mini"
        assert s.llm.thinking_enabled is True
        assert s.llm.temperature["evaluation"] == 0.7

    def test_generation_methods_force_manual(self) -> None:
        s = Settings()
        assert s.app.generation_methods == ["manual"]

        config_module.apply_user_settings(s, {"generation_methods": ["git", "course", "git"]})
        assert s.app.generation_methods == ["manual", "git", "course"]

        config_module.apply_user_settings(s, {"generation_methods": []})
        assert s.app.generation_methods == ["manual"]

        from backend.api.settings import SettingsUpdate

        parsed = SettingsUpdate(generation_methods=["git"])
        assert parsed.generation_methods == ["manual", "git"]

    def test_update_saves_api_key_encrypted(
        self, monkeypatch: pytest.MonkeyPatch, tmp_dir: Path
    ) -> None:
        settings = Settings()
        settings_path = tmp_dir / "user_settings.json"
        monkeypatch.setattr(config_module, "get_settings", lambda: settings)
        monkeypatch.setattr(config_module, "_get_user_settings_path", lambda: settings_path)
        monkeypatch.setattr(secret_store, "save_secret", lambda value, **kwargs: True)

        result = config_module.update_and_save_user_settings({
            "llm_api_key": "sk-secret-from-page",
            "default_template_id": "academic",
        })

        assert settings.llm.api_key == "sk-secret-from-page"
        assert result["api_key_configured"] is True
        stored = settings_path.read_text(encoding="utf-8")
        assert "sk-secret-from-page" not in stored
        assert "academic" in stored

    def test_migrate_legacy_llm_yaml_once(
        self, monkeypatch: pytest.MonkeyPatch, tmp_dir: Path
    ) -> None:
        legacy = tmp_dir / "llm.yaml"
        legacy.write_text(
            "provider: openai\napi_key: sk-legacy-key\ndefault_model: gpt-4o-mini\n",
            encoding="utf-8",
        )
        saved_keys: list[str] = []
        monkeypatch.setattr(config_module, "_get_user_settings_path", lambda: tmp_dir / "user_settings.json")
        monkeypatch.setattr(config_module, "_legacy_llm_path", lambda cfg_dir: legacy)
        monkeypatch.setattr(
            secret_store,
            "save_secret",
            lambda value, **kwargs: saved_keys.append(value) or True,
        )

        data = config_module._migrate_legacy_llm_yaml(tmp_dir, {})

        assert data["llm_provider"] == "openai"
        assert data["llm_default_model"] == "gpt-4o-mini"
        assert data["llm_migrated"] is True
        assert saved_keys == ["sk-legacy-key"]
        assert "sk-legacy-key" not in legacy.read_text(encoding="utf-8")
        assert "sk-legacy-key" not in (tmp_dir / "user_settings.json").read_text(encoding="utf-8")

        # 再次调用不会重复迁移
        assert config_module._migrate_legacy_llm_yaml(tmp_dir, data) is data


class TestDirectoryConventions:
    """三个核心目录（工程 / 输出 / 数据）的默认值与覆盖。"""

    def test_default_directory_constants(self) -> None:
        """目录常量集中定义，且三者互不混淆。"""
        assert config_module.DEFAULT_PROJECT_ROOTS
        assert config_module.DEFAULT_OUTPUT_DIR == "./data/reports"
        assert config_module.DEFAULT_DATA_DIR == "./data"
        # 工程根是主目录下的相对配置，输出/数据都在数据目录体系内
        assert all(str(r).startswith("~") for r in config_module.DEFAULT_PROJECT_ROOTS)
        assert config_module.DEFAULT_OUTPUT_DIR.startswith(
            config_module.DEFAULT_DATA_DIR
        )

    def test_defaults_aligned_across_models(self) -> None:
        """ReportConfig / DatabaseConfig 的默认值引用同一组目录常量。"""
        s = Settings()
        assert s.report.course_repo_roots == list(config_module.DEFAULT_PROJECT_ROOTS)
        assert s.report.output_dir == config_module.DEFAULT_OUTPUT_DIR
        assert s.report.screenshot_dir == f"{config_module.DEFAULT_DATA_DIR}/screenshots"
        assert s.report.asset_dir == f"{config_module.DEFAULT_DATA_DIR}/assets"
        assert s.database.url == (
            f"sqlite+aiosqlite:///{config_module.DEFAULT_DATA_DIR}/app.db"
        )

    def test_course_repo_roots_not_shared_mutable_default(self) -> None:
        """两个实例的工程目录列表互不共享，避免一处修改污染全局。"""
        a, b = Settings(), Settings()
        a.report.course_repo_roots.append("/tmp/extra")
        assert "/tmp/extra" not in b.report.course_repo_roots

    def test_env_overrides_for_container_paths(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """compose 注入的容器路径能覆盖工程目录与输出目录。"""
        monkeypatch.setenv("CRG_REPORT__OUTPUT_DIR", "/workspace/output")
        s = Settings()
        config_module._apply_env_overrides(s)
        assert s.report.output_dir == "/workspace/output"

    def test_no_hardcoded_local_absolute_path_in_defaults(self) -> None:
        """默认配置不再出现本机真实绝对路径（WaliCode 仅作为主目录下的相对名）。"""
        s = Settings()
        all_defaults = " ".join(
            [str(s.report.course_repo_roots), s.report.output_dir, s.database.url]
        )
        assert "/Users/kylo" not in all_defaults


class TestReloadExcludes:
    """热重载不得监控运行时数据目录，避免生成报告时服务自重启、内存任务丢失。"""

    def test_runtime_dirs_excluded_from_watch(self) -> None:
        from main import _reload_excludes
        from uvicorn.config import Config
        from uvicorn.supervisors.watchfilesreload import FileFilter

        excludes = _reload_excludes()
        root = Path(__file__).resolve().parents[2]
        assert all(Path(e).is_absolute() for e in excludes if not e.startswith("*"))
        cfg = Config("backend.app:app", reload=True, reload_excludes=excludes)
        watch_filter = FileFilter(cfg)

        # 运行时目录里的 .py 变动不得触发重载（Git 快照 / 代码头备份等）
        for runtime_file in (
            root / "data/git-snapshots/.tmp-abc/常规课/app.py",
            root / "data/code-header-backups/foo-20261223.py",
            root / "logs/tmp.py",
        ):
            assert not watch_filter(runtime_file), f"不应触发重载: {runtime_file}"

        # 真正的代码改动仍应触发重载
        assert watch_filter(root / "backend/api/reports.py")
        assert watch_filter(root / "main.py")
