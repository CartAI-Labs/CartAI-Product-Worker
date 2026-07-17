from typing import AsyncIterator, Protocol

from src.domain.extraction_result import ExtractionUnitResult
from src.domain.product import ProductSchema


class FileStoragePort(Protocol):
    """
    Driven Port (Output).
    Defines the contract for interacting with object storage (S3 / MinIO).
    """

    async def upload_file(self, file_name: str, content: bytes) -> str:
        """Uploads a file to storage and returns its unique URI (e.g., s3://...)."""
        ...

    async def download_file(self, file_uri: str) -> bytes:
        """Downloads a file from storage given its URI."""
        ...


class EventPublisherPort(Protocol):
    """
    Driven Port (Output).
    Defines the contract for publishing events (e.g., to Kafka) without coupling
    the domain to any specific messaging technology.
    """

    async def publish_raw_catalog_received(self, file_uri: str) -> None:
        """Publishes the internal event that a new catalog has been uploaded to S3."""
        ...

    async def publish_product_ready(self, product: ProductSchema) -> None:
        """Publishes a successfully extracted product to the downstream system."""
        ...

    async def publish_dead_letter(self, file_path: str, error_reason: str) -> None:
        """Publishes a failed processing attempt to the Dead Letter Queue."""
        ...


class AiExtractionPort(Protocol):
    """
    Driven Port (Output).
    Defines the contract for the AI engine to extract products from a document.
    """

    def extract_products_from_file(self, file_bytes: bytes, mime_type: str) -> AsyncIterator[ExtractionUnitResult]:
        """
        Takes raw file bytes (image, PDF, or text) and yields one result per
        extraction unit (e.g. one per PDF page) as each one completes. A
        failure in one unit must never abort the others.
        """
        ...


class TranslationPort(Protocol):
    """
    Defines the contract for an external translation service.
    """

    async def translate_text(self, text: str, target_language: str) -> str:
        """
        Translates a given text into the target language.
        """
        ...
