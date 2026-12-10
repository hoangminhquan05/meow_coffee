"""Lớp chặn cấu hình: chỉ chạy với Firebase thật meowcoffee-cb07b và khóa nằm ngoài repo."""

import json

import pytest

from app import config

WEATHER_VARS = ("OWM_API_KEY", "WEATHER_COLD_MIN", "WEATHER_HOT_MAX", "WEATHER_CACHE_SECONDS",
                "POPULAR_CACHE_SECONDS")


def _key(path, project="meowcoffee-cb07b", kind="service_account"):
    path.write_text(json.dumps({"type": kind, "project_id": project}), encoding="utf-8")
    return path


@pytest.fixture
def env(monkeypatch, tmp_path):
    for name in config.EMULATOR_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("KAGGLE_LLM_FILE", raising=False)
    monkeypatch.delenv("USE_MOCK_LLM", raising=False)
    for name in WEATHER_VARS:
        monkeypatch.delenv(name, raising=False)
    # không đọc .env thật của máy dev (có thể có key OpenWeatherMap)
    monkeypatch.setattr(config, "ENV_FILE", tmp_path / "missing.env")
    monkeypatch.setenv("FIREBASE_PROJECT_ID", "meowcoffee-cb07b")
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(_key(tmp_path / "sa.json")))
    return monkeypatch, tmp_path


def test_ok(env):
    cfg = config.load()
    assert cfg.project_id == "meowcoffee-cb07b"
    assert cfg.use_mock_llm is False  # mặc định: model thật trên Kaggle
    assert str(cfg.llm_file) == config.DEFAULT_LLM_FILE


@pytest.mark.parametrize("value, expected", [("1", True), ("0", False)])
def test_use_mock_llm_opt_in(env, value, expected):
    env[0].setenv("USE_MOCK_LLM", value)
    assert config.load().use_mock_llm is expected


def test_llm_file_inside_repo_rejected(env):
    env[0].setenv("KAGGLE_LLM_FILE", str(config.REPO_ROOT / "kaggle_llm.json"))
    with pytest.raises(config.ConfigError, match="Kaggle"):
        config.load()


def test_missing_project(env):
    env[0].delenv("FIREBASE_PROJECT_ID")
    with pytest.raises(config.ConfigError, match="FIREBASE_PROJECT_ID"):
        config.load()


def test_wrong_project(env):
    env[0].setenv("FIREBASE_PROJECT_ID", "some-other-project")
    with pytest.raises(config.ConfigError, match="phải là"):
        config.load()


def test_missing_key_file(env):
    env[0].setenv("GOOGLE_APPLICATION_CREDENTIALS", str(env[1] / "nope.json"))
    with pytest.raises(config.ConfigError, match="Không thấy file khóa"):
        config.load()


def test_key_of_other_project(env):
    env[0].setenv("GOOGLE_APPLICATION_CREDENTIALS", str(_key(env[1] / "x.json", project="other")))
    with pytest.raises(config.ConfigError, match="thuộc project"):
        config.load()


def test_key_not_service_account(env):
    env[0].setenv("GOOGLE_APPLICATION_CREDENTIALS", str(_key(env[1] / "x.json", kind="authorized_user")))
    with pytest.raises(config.ConfigError, match="service_account"):
        config.load()


def test_key_inside_repo_rejected(env, monkeypatch):
    # Giả lập thư mục dự án chứa file khóa.
    monkeypatch.setattr(config, "REPO_ROOT", env[1])
    with pytest.raises(config.ConfigError, match="trong thư mục dự án"):
        config.load()


@pytest.mark.parametrize("name", config.EMULATOR_VARS)
def test_emulator_var_rejected(env, name):
    env[0].setenv(name, "127.0.0.1:8080")
    with pytest.raises(config.ConfigError, match="Emulator"):
        config.load()


def test_weather_defaults_without_key(env):
    w = config.load().weather
    assert (w.api_key, w.cold_min, w.hot_max, w.cache_seconds) == (None, 30.0, 22.0, 600)


def test_weather_from_env_file(env):
    monkeypatch, tmp_path = env
    env_file = tmp_path / ".env"
    env_file.write_text("OWM_API_KEY=abc123\nWEATHER_COLD_MIN=31\nWEATHER_HOT_MAX=20\n",
                        encoding="utf-8")
    w = config.load(env_file).weather
    assert (w.api_key, w.cold_min, w.hot_max) == ("abc123", 31.0, 20.0)


def test_real_env_beats_env_file(env):
    monkeypatch, tmp_path = env
    env_file = tmp_path / ".env"
    env_file.write_text("OWM_API_KEY=from_file\n", encoding="utf-8")
    monkeypatch.setenv("OWM_API_KEY", "from_env")
    assert config.load(env_file).weather.api_key == "from_env"


@pytest.mark.parametrize("name, value", [("WEATHER_COLD_MIN", "abc"), ("WEATHER_HOT_MAX", "99"),
                                         ("WEATHER_HOT_MAX", "35")])
def test_weather_bad_numbers_rejected(env, name, value):
    monkeypatch, _ = env
    monkeypatch.setenv(name, value)
    with pytest.raises(config.ConfigError):
        config.load()


def test_popular_cache_seconds(env):
    monkeypatch, _ = env
    assert config.load().popular_cache_seconds == 3600
    monkeypatch.setenv("POPULAR_CACHE_SECONDS", "900")
    assert config.load().popular_cache_seconds == 900
    monkeypatch.setenv("POPULAR_CACHE_SECONDS", "-1")
    with pytest.raises(config.ConfigError):
        config.load()
