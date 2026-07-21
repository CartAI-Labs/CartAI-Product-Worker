import logging
import mimetypes

from src.domain.ports import AiExtractionPort, EventPublisherPort, FileStoragePort

logger = logging.getLogger(__name__)


class ProcessCatalogUseCase:
    """
    Application Service / Use Case.
    Orchestrates the catalog extraction process, completely decoupled from
    specific frameworks.
    """

    def __init__(
        self, ai_gateway: AiExtractionPort, event_publisher: EventPublisherPort, storage: FileStoragePort
    ) -> None:
        """
        Constructor Dependency Injection.
        """
        self.ai_gateway = ai_gateway
        self.event_publisher = event_publisher
        self.storage = storage

    async def execute(self, s3_uri: str) -> None:
        """
        Executes the business logic:
        1. Downloads the file from MinIO/S3.
        2. Calls the AI Port to extract products, unit by unit (e.g. one PDF page at a time).
        3. Publishes each unit's products as soon as it completes.
        4. A unit failing doesn't abort the others; only a total failure (nothing
           extracted at all) is treated as catastrophic.
        """
        logger.info(f"Starting product extraction process for {s3_uri}...")

        succeeded_units = 0
        failed_units = 0
        total_units: int | None = None
        last_error: str | None = None

        try:
            file_bytes = await self.storage.download_file(s3_uri)
            mime_type, _ = mimetypes.guess_type(s3_uri)
            if not mime_type:
                mime_type = "application/octet-stream"

            async for unit in self.ai_gateway.extract_products_from_file(file_bytes, mime_type):
                total_units = unit.total_units

                if unit.error is not None:
                    failed_units += 1
                    last_error = unit.error
                    logger.error(f"Unit {unit.unit_index + 1}/{unit.total_units} failed for {s3_uri}: {unit.error}")
                    continue

                succeeded_units += 1
                for product in unit.products:
                    await self.event_publisher.publish_product_ready(product)

            if succeeded_units == 0:
                raise RuntimeError(last_error or "AI extraction produced no successful units.")

        except Exception as e:
            logger.error(f"Critical failure processing {s3_uri}: {str(e)}")
            await self.event_publisher.publish_dead_letter(file_path=s3_uri, error_reason=str(e))
            # Re-raise to ensure the caller (Kafka Consumer) doesn't commit the offset
            raise

        if failed_units > 0:
            # Partial failure: real products were already published above. Must NOT
            # raise here — that would leave the offset uncommitted, and redelivery
            # would republish the units that already succeeded.
            error_reason = f"{failed_units}/{total_units} unit(s) failed. Last error: {last_error}"
            logger.warning(f"Partial failure processing {s3_uri}: {error_reason}")
            await self.event_publisher.publish_dead_letter(file_path=s3_uri, error_reason=error_reason)
            return

        logger.info(f"Successfully processed and published {succeeded_units}/{total_units} units from {s3_uri}.")
