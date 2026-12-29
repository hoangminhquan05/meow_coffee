"""Lớp chặn cấu hình: chỉ chạy với Firebase thật meowcoffee-cb07b và khóa nằm ngoài repo."""

import json

import pytest

from app import config

WEATHER_VARS = ("OWM_API_KEY", "WEATHER_COLD_MIN", "WEATHER_HOT_MAX", "WEATHER_CACHE_SECONDS",
                "POPULAR_CACHE_SECONDS")
LLM_VARS = ("LLM_MODE", "LOCAL_LLM_URL", "LOCAL_LLM_MODEL", "LLM_TIMEOUT", "CHAT_DEBUG_LOG", "API_LLM_URL", "API_LLM_MODEL", "API_LLM_KEY_FILE")


def _key(path, project="meowcoffee-cb07b", kind="service_account"):
    path.write_text(json.dumps({"type": kind, "project_id": project}), encoding="utf-8")
    return path


@pytest.fixture
def env(monkeypatch, tmp_path):
    for name in config.EMULATOR_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("KAGGLE_LLM_FILE", raising=False)
    for name in WEATHER_VARS + LLM_VARS:
        monkeypatch.delenv(name, raising=False)
    # không đọc .env thật của máy dev (có thể có key OpenWeatherMap)
    monkeypatch.setattr(config, "ENV_FILE", tmp_path / "missing.env")
    monkeypatch.setenv("FIREBASE_PROJECT_ID", "meowcoffee-cb07b")
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(_key(tmp_path / "sa.json")))
    return monkeypatch, tmp_path


def test_ok(env):
    cfg = config.load()
    assert cfg.project_id == "meowcoffee-cb07b"
    # mặc định: model trên Kaggle, như trước khi có LLM_MODE
    assert cfg.llm.mode == "kaggle"
    assert str(cfg.llm.file) == config.DEFAULT_LLM_FILE
    assert cfg.llm.timeout == 5


# ---- LLM_MODE: chọn chạy model trên Kaggle hay máy local ---------------------------------

@pytest.mark.parametrize("value", ["local", "LOCAL", " Local "])
def test_llm_mode_local_defaults(env, value):
    env[0].setenv("LLM_MODE", value)
    llm = config.load().llm
    assert (llm.mode, llm.local_url, llm.local_model) == (
        "local", "http://127.0.0.1:11434", "meow-tools-v2")


def test_llm_mode_local_custom(env):
    for name, value in (("LLM_MODE", "local"), ("LOCAL_LLM_URL", "http://localhost:11500/"),
                        ("LOCAL_LLM_MODEL", "meow-tools-v2"), ("LLM_TIMEOUT", "30")):
        env[0].setenv(name, value)
    llm = config.load().llm
    assert (llm.local_url, llm.local_model, llm.timeout) == (
        "http://localhost:11500/", "meow-tools-v2", 30)


@pytest.mark.parametrize("value", ["locl", "colab", "mock"])
def test_llm_mode_typo_stops(env, value):
    """Ghi sai → dừng ngay, không lặng lẽ chạy nhầm nơi."""
    env[0].setenv("LLM_MODE", value)
    with pytest.raises(config.ConfigError, match="LLM_MODE"):
        config.load()


@pytest.mark.parametrize("url", ["http://192.168.1.20:11434", "https://abc.trycloudflare.com",
                                 "http://0.0.0.0:11434", "127.0.0.1:11434"])
def test_local_url_must_be_loopback(env, url):
    """Model ở máy khác phải đi đường kaggle (https + token), không gọi trần qua mạng."""
    env[0].setenv("LLM_MODE", "local")
    env[0].setenv("LOCAL_LLM_URL", url)
    with pytest.raises(config.ConfigError, match="localhost"):
        config.load()


def test_local_url_ignored_in_kaggle_mode(env):
    env[0].setenv("LOCAL_LLM_URL", "http://192.168.1.20:11434")
    assert config.load().llm.mode == "kaggle"


@pytest.mark.parametrize("value", ["0", "500", "nhanh"])
def test_llm_timeout_invalid(env, value):
    env[0].setenv("LLM_TIMEOUT", value)
    with pytest.raises(config.ConfigError, match="LLM_TIMEOUT"):
        config.load()


# ---- LLM_MODE=api -----------------------------------------------------------------------

@pytest.fixture
def api_env(env):
    key = env[1] / "api_key.txt"
    key.write_text("khoa-bi-mat-123\n", encoding="utf-8")
    env[0].setenv("LLM_MODE", "api")
    env[0].setenv("API_LLM_KEY_FILE", str(key))
    return env


def test_llm_mode_api(api_env):
    llm = config.load().llm
    assert (llm.mode, llm.api_url, llm.api_model) == ("api", config.DEFAULT_API_URL, "gemini-3.5-flash-lite")
    assert "khoa-bi-mat" not in repr(llm)  # config chỉ giữ đường dẫn, không giữ khóa


def test_api_provider_and_model_come_from_env(api_env):
    api_env[0].setenv("API_LLM_URL", "https://ai.example/v1/")
    api_env[0].setenv("API_LLM_MODEL", "model-khac")
    llm = config.load().llm
    assert (llm.api_url, llm.api_model) == ("https://ai.example/v1", "model-khac")


def test_api_url_must_be_https(api_env):
    api_env[0].setenv("API_LLM_URL", "http://ai.example/v1")
    with pytest.raises(config.ConfigError, match="https"):
        config.load()


def test_api_key_missing_or_empty_stops(api_env):
    monkeypatch, tmp = api_env
    (tmp / "api_key.txt").write_text(" \n", encoding="utf-8")
    with pytest.raises(config.ConfigError, match="khóa API"):
        config.load()
    monkeypatch.setenv("API_LLM_KEY_FILE", str(tmp / "khong-co.txt"))
    with pytest.raises(config.ConfigError, match="khóa API"):
        config.load()


def test_api_key_inside_repo_rejected(api_env):
    api_env[0].setenv("API_LLM_KEY_FILE", str(config.REPO_ROOT / "README.md"))
    with pytest.raises(config.ConfigError, match="thư mục dự án"):
        config.load()


@pytest.mark.parametrize("mode", ["local", "kaggle"])
def test_other_modes_do_not_need_an_api_key(env, mode):
    env[0].setenv("LLM_MODE", mode)
    env[0].setenv("API_LLM_KEY_FILE", str(env[1] / "khong-co.txt"))
    assert config.load().llm.mode == mode


def test_llm_mode_from_env_file(env):
    monkeypatch, tmp = env
    # setenv rồi delenv: khi test xong biến được trả về trạng thái "không có" (load_dotenv ghi thẳng
    # vào os.environ, không qua monkeypatch)
    monkeypatch.setenv("LLM_MODE", "x")
    monkeypatch.delenv("LLM_MODE")
    path = tmp / ".env"
    path.write_text("LLM_MODE=local\n", encoding="utf-8")
    assert config.load(path).llm.mode == "local"


def test_load_llm_without_firebase(env):
    """Scripts eval / latency / llm_ping chỉ cần phần model, không cần khóa Firebase."""
    env[0].delenv("FIREBASE_PROJECT_ID")
    env[0].delenv("GOOGLE_APPLICATION_CREDENTIALS")
    env[0].setenv("LLM_MODE", "local")
    assert config.load_llm().mode == "local"


def test_no_mock_llm_switch(env):
    """Backend chỉ chạy model thật: không còn công tắc USE_MOCK_LLM."""
    env[0].setenv("USE_MOCK_LLM", "1")
    assert not hasattr(config.load(), "use_mock_llm")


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
