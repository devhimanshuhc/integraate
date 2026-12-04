import logging

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App-wide configs"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = Field(default="Integraate AI Agents API")
    DEBUG: bool = Field(default=False)
    LOG_LEVEL: str = Field(default="INFO")
    DATABASE_URL: str = Field(
        default="postgresql+asyncpg://integraate:integraate@localhost:5432/integraate"
    )
    CORS_ORIGINS: list[str] = Field(default=["http://localhost:3000"])

    def get_logger(self):
        logger = logging.getLogger(__name__)
        logger.setLevel(self.LOG_LEVEL)
        return logger


config = Settings()
logger = config.get_logger()
