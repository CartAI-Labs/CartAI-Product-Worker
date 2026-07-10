from typing import Protocol
from src.domain.product import ProductSchema


class EventPublisherPort(Protocol):
    """
    Driven Port (Output).
    Defines the contract for publishing events (e.g., to Kafka) without coupling 
    the domain to any specific messaging technology.
    """
    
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
    
    async def extract_products_from_text(self, text_content: str) -> list[ProductSchema]:
        """
        Takes raw extracted text and returns a structured list of ProductSchemas.
        """
        ...
