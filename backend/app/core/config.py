"""全局配置（pydantic-settings，读 .env）。"""
from functools import lru_cache
from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]  # backend/


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    app_env: str = "dev"
    host: str = "127.0.0.1"
    port: int = 9000

    database_url: str = (
        "mysql+pymysql://uav_its:uavits_dev_2026@127.0.0.1:3306/uav_its?charset=utf8mb4"
    )

    jwt_secret: str = "dev-only-change-me"
    bootstrap_admin_password: str = ""
    jwt_access_expire_min: int = 120
    jwt_refresh_expire_days: int = 7

    ai_service_url: str = "http://127.0.0.1:8000"
    llm_enabled: bool = False
    llm_base_url: str = "https://api.deepseek.com/v1"
    llm_api_key: str = ""
    llm_model: str = "deepseek-chat"
    llm_timeout_seconds: float = 40.0

    upload_dir: str = "uploads"
    image_max_mb: int = 50
    video_max_mb: int = 1024
    video_private_dir: str = "private_uploads"
    video_max_sampled_frames: int = 900

    redis_url: str = ""
    redis_key_prefix: str = "uav_its"

    storage_backend: str = "local"
    obs_endpoint: str = ""
    obs_ak: str = ""
    obs_sk: str = ""
    obs_bucket: str = ""
    obs_region: str = "cn-north-4"
    obs_prefix: str = "uav-its"

    demo_login_enabled: bool = False
    demo_admin_password: str = ""
    demo_operator_password: str = ""
    demo_reviewer_password: str = ""
    demo_decision_password: str = ""
    demo_viewer_password: str = ""

    @model_validator(mode="after")
    def validate_production_credentials(self):
        if self.app_env.strip().lower() == "prod":
            if len(self.jwt_secret) < 32 or self.jwt_secret == "dev-only-change-me":
                raise ValueError("生产环境必须设置至少 32 字符的 JWT_SECRET")
            if "uavits_dev_2026" in self.database_url:
                raise ValueError("生产环境不能使用开发数据库口令")
        return self

    @property
    def demo_login_available(self) -> bool:
        return self.app_env.strip().lower() in {"dev", "demo"} and self.demo_login_enabled is True

    @property
    def demo_passwords(self) -> dict[str, str]:
        values = {
            "admin": self.demo_admin_password,
            "operator": self.demo_operator_password,
            "reviewer": self.demo_reviewer_password,
            "decision": self.demo_decision_password,
            "viewer": self.demo_viewer_password,
        }
        return {role: password for role, password in values.items() if password}

    @property
    def llm_configured(self) -> bool:
        return self.llm_enabled and bool(self.llm_api_key.strip() and self.llm_base_url.strip())

    @property
    def upload_path(self) -> Path:
        p = BASE_DIR / self.upload_dir
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def video_private_path(self) -> Path:
        p = BASE_DIR / self.video_private_dir
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def knowledge_path(self) -> Path:
        return BASE_DIR / "knowledge"


@lru_cache
def get_settings() -> Settings:
    return Settings()
