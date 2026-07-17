"""Application configuration loaded from environment variables."""

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["development", "test", "staging", "production"]


class Settings(BaseSettings):
    """Validated settings for the control plane process."""

    model_config = SettingsConfigDict(
        env_prefix="VSHOP_",
        env_file=".env",
        extra="ignore",
    )

    app_name: str = "VoiceShop Control Plane"
    environment: Environment = "development"
    database_url: str = (
        "postgresql+asyncpg://voiceshop:voiceshop@localhost:5432/voiceshop_control_plane"
    )
