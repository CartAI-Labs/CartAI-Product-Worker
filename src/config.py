from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Global application settings.
    Automatically reads from environment variables or a .env file.
    Equivalent to Spring Boot's @ConfigurationProperties.
    """

    # Kafka
    kafka_broker: str = "localhost:9092"

    # MinIO / S3
    minio_url: str = "http://localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "cartai-catalogs-tmp"
    minio_auto_provision: bool = Field(default=True, alias="MINIO_AUTO_PROVISION")

    # LLM (LiteLLM)
    llm_model: str = Field(default="ollama/qwen2.5-vl", alias="LLM_MODEL")
    llm_base_url: str = Field(default="http://localhost:11434", alias="LLM_BASE_URL")

    # CORS
    cors_origins: list[str] = Field(default=["http://localhost:5173", "http://127.0.0.1:5173"], alias="CORS_ORIGINS")
    cors_methods: list[str] = Field(default=["*"], alias="CORS_METHODS")
    cors_headers: list[str] = Field(default=["*"], alias="CORS_HEADERS")

    # Enables reading from a local .env file automatically if it exists
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


# Singleton instance to be imported across the application
settings = Settings()
