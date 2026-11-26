"""应用配置，来源于环境变量与 backend/.env。"""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR: Path = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """全局配置项。"""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "agent-demo-backend"
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    dashscope_api_key: str = ""
    llm_base_url: str = (
        "https://llm-vwag97ghrr7p62xg.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
    )
    llm_model: str = "qwen4-max"


settings = Settings()
