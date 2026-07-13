from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Global application settings.
    Automatically reads from environment variables or a .env file.
    Equivalent to Spring Boot's @ConfigurationProperties.
    """

    # AI / LLM
    allowed_mime_types: set[str] = Field(
        default={
            "image/jpeg",
            "image/png",
            "image/webp",
            "application/pdf",
            "text/plain",
            "text/markdown",
            "text/csv",
        },
        alias="ALLOWED_MIME_TYPES",
    )
    llm_base_url: str = Field(default="http://localhost:11434", alias="LLM_BASE_URL")
    llm_model: str = Field(default="ollama/qwen2.5vl:3b", alias="LLM_MODEL")

    # CORS
    cors_headers: list[str] = Field(default=["*"], alias="CORS_HEADERS")
    cors_methods: list[str] = Field(default=["*"], alias="CORS_METHODS")
    cors_origins: list[str] = Field(default=["http://localhost:5173", "http://127.0.0.1:5173"], alias="CORS_ORIGINS")

    # GCP
    gcp_project_id: str = Field(default="cartai-dev-123", alias="GCP_PROJECT_ID")
    target_language: str = Field(default="es", alias="TARGET_LANGUAGE")

    # Kafka
    kafka_broker: str = "localhost:9092"

    # MinIO / S3
    minio_access_key: str = "minioadmin"
    minio_auto_provision: bool = Field(default=True, alias="MINIO_AUTO_PROVISION")
    minio_bucket: str = "cartai-catalogs-tmp"
    minio_secret_key: str = "minioadmin"
    minio_url: str = "http://localhost:9000"

    # Enables reading from a local .env file automatically if it exists
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


# Singleton instance to be imported across the application
settings = Settings()
