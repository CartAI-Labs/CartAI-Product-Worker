import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.application.process_catalog import ProcessCatalogUseCase
from src.config import settings
from src.infrastructure.ai_adapter import LiteLLMAdapter
from src.infrastructure.api import init_api
from src.infrastructure.api import router as api_router
from src.infrastructure.kafka_adapter import KafkaEventPublisher
from src.infrastructure.kafka_consumer import KafkaBackgroundConsumer
from src.infrastructure.storage_adapter import MinioStorageAdapter
from src.infrastructure.translation_adapter import GCPTranslationAdapter

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)

# --- MANUAL DEPENDENCY INJECTION (Composition Root) ---
kafka_publisher = KafkaEventPublisher(bootstrap_servers=settings.kafka_broker)

storage_adapter = MinioStorageAdapter(
    endpoint_url=settings.minio_url,
    access_key=settings.minio_access_key,
    secret_key=settings.minio_secret_key,
    bucket_name=settings.minio_bucket,
)

ai_adapter = LiteLLMAdapter(
    model_name=settings.llm_model, allowed_mime_types=settings.allowed_mime_types, api_base=settings.llm_base_url
)

translation_adapter = GCPTranslationAdapter(project_id=settings.gcp_project_id)

use_case = ProcessCatalogUseCase(
    ai_gateway=ai_adapter,
    event_publisher=kafka_publisher,
    storage=storage_adapter,
    translator=translation_adapter,
    target_language=settings.target_language,
)

kafka_consumer = KafkaBackgroundConsumer(bootstrap_servers=settings.kafka_broker, use_case=use_case)


# --- APPLICATION LIFECYCLE ---
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Manages background connections when the server starts and stops.
    """
    logger.info("Starting CartAI Product Worker...")

    # Auto-provision MinIO bucket
    if settings.minio_auto_provision:
        await storage_adapter.setup_bucket()

    init_api(event_publisher=kafka_publisher, storage_port=storage_adapter)

    await kafka_publisher.start()
    await kafka_consumer.start()

    yield

    logger.info("Shutting down CartAI Product Worker...")
    await kafka_consumer.stop()
    await kafka_publisher.stop()


# --- FASTAPI INSTANCE ---
app = FastAPI(
    title="CartAI Product Worker", description="Async ingestion and AI processing for catalogs", lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=settings.cors_methods,
    allow_headers=settings.cors_headers,
)

app.include_router(api_router)

if __name__ == "__main__":
    uvicorn.run("src.main:app", host="0.0.0.0", port=8000, reload=True)
