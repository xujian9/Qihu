from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    database_url: str | None = None
    mysql_host: str = "127.0.0.1"
    mysql_port: int = 3306
    mysql_database: str = "qihu"
    mysql_user: str = "qihu"
    mysql_password: SecretStr = SecretStr("")
    redis_url: str = "redis://127.0.0.1:6379/0"
    jwt_secret: SecretStr = Field(min_length=32)
    session_minutes: int = Field(default=120, ge=5, le=1440)
    cookie_secure: bool = False
    care_push_key: Path | None = None
    care_push_subject: str = ""
    care_push_use_system_proxy: bool = False
    personal_memory_dir: Path = Path(__file__).resolve().parents[2] / ".personal-memory"
    companion_llm_base_url: str = ""
    companion_llm_model: str = ""
    companion_llm_api_key: SecretStr = SecretStr("")
    companion_llm_backend: Literal["dashscope", "llama_cpp"] = "dashscope"
    companion_local_first: bool = False
    llm_enabled: bool = False
    companion_diagnostics: bool = False
    intent_shadow_enabled: bool = False
    intent_shadow_actor_ids: list[str] = Field(default_factory=list)
    intent_shadow_min_confidence: float = Field(default=0.8, ge=0.5, le=1)
    intent_shadow_timeout_seconds: float = Field(default=0.5, gt=0, le=3)
    llm_isolated_test: bool = False
    llm_grounded_enabled: bool = False
    llm_test_actor_ids: list[str] = Field(default_factory=list)
    llm_test_elder_ids: list[str] = Field(default_factory=list)
    llm_daily_calls: int = Field(default=10, ge=1, le=100)
    llm_daily_token_budget: int = Field(default=30000, ge=1, le=500000)
    llm_input_budget: int = Field(default=4800, ge=256, le=12000)
    llm_output_max_tokens: int = Field(default=320, ge=32, le=768)
    llm_timeout_seconds: float = Field(default=10, ge=1, le=20)
    vidu_video_enabled: bool = False
    vidu_api_key: SecretStr = SecretStr("")
    vidu_base_url: str = "https://api.vidu.com"
    vidu_avatar_image_url: str = ""
    vidu_test_elder_ids: list[str] = Field(default_factory=list)
    vidu_max_seconds: int = Field(default=120, ge=30, le=300)
    local_speech_enabled: bool = False
    local_speech_script: Path | None = None
    breeze_tts_url: str = ""
    breeze_tts_voice_id: str = "qihu_family"
    breeze_tts_instruction: str = "一位声音温暖、柔和、吐字清晰的年轻女性，亲切自然地陪伴长辈说话。"
    breeze_tts_timeout_seconds: float = Field(default=25.0, ge=3.0, le=60.0)
    local_asr_mandarin_dir: Path | None = None
    local_asr_cantonese_dir: Path | None = None
    local_vision_url: str = ""
    cors_origins: list[str] = [
        "http://127.0.0.1:4311",
        "http://localhost:4311",
        "http://127.0.0.1:4312",
        "http://localhost:4312",
    ]

    @property
    def connection_url(self) -> str | URL:
        return self.database_url or URL.create(
            "mysql+pymysql",
            self.mysql_user,
            self.mysql_password.get_secret_value(),
            self.mysql_host,
            self.mysql_port,
            self.mysql_database,
            {"charset": "utf8mb4"},
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
