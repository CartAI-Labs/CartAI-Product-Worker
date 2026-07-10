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

    # LLM (LiteLLM)
    llm_model: str = "ollama/qwen2.5-vl"
    llm_base_url: str = "http://localhost:11434"

    # Enables reading from a local .env file automatically if it exists
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


# Singleton instance to be imported across the application
settings = Settings()
