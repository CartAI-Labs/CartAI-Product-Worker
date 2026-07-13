import logging
import mimetypes

from src.domain.ports import AiExtractionPort, EventPublisherPort, FileStoragePort, TranslationPort
from src.domain.product import ProductSchema

logger = logging.getLogger(__name__)


class ProcessCatalogUseCase:
    """
    Application Service / Use Case.
    Orchestrates the catalog extraction process, completely decoupled from
    specific frameworks.
    """

    def __init__(
        self,
        ai_gateway: AiExtractionPort,
        event_publisher: EventPublisherPort,
        storage: FileStoragePort,
        translator: TranslationPort,
        target_language: str = "es",
    ) -> None:
        """
        Constructor Dependency Injection.
        """
        self.ai_gateway = ai_gateway
        self.event_publisher = event_publisher
        self.storage = storage
        self.translator = translator
        self.target_language = target_language

    async def execute(self, s3_uri: str) -> None:
        """
        Executes the business logic:
        1. Downloads the file from MinIO/S3.
        2. Calls the AI Port to extract products.
        3. Evaluates and publishes them via the Event Publisher Port.
        """
        logger.info(f"Starting product extraction process for {s3_uri}...")

        try:
            # 1. Download file from storage
            file_bytes = await self.storage.download_file(s3_uri)
            mime_type, _ = mimetypes.guess_type(s3_uri)
            if not mime_type:
                mime_type = "application/octet-stream"

            # 2. Extract structured data using the AI Port
            products: list[ProductSchema] = await self.ai_gateway.extract_products_from_file(file_bytes, mime_type)

            # 3. Translate and publish
            for product in products:
                try:
                    if product.description:
                        translated_desc = await self.translator.translate_text(
                            product.description, self.target_language
                        )
                        product.description = translated_desc

                    await self.event_publisher.publish_product_ready(product)
                except Exception as e:
                    logger.error(f"Failed to process product {product.sku}: {str(e)}")

            logger.info(f"Successfully processed and published {len(products)} products from {s3_uri}.")

        except Exception as e:
            logger.error(f"Critical failure processing {s3_uri}: {str(e)}")
            # 4. Route to DLQ on crash
            await self.event_publisher.publish_dead_letter(file_path=s3_uri, error_reason=str(e))
            # Re-raise to ensure the caller (Kafka Consumer) doesn't commit the offset
            raise
