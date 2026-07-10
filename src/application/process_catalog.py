import logging
from src.domain.ports import EventPublisherPort, AiExtractionPort, FileStoragePort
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
        storage: FileStoragePort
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
        2. Calls the AI Port to extract products.
        3. Evaluates and publishes them via the Event Publisher Port.
        """
        logger.info(f"Starting product extraction process for {s3_uri}...")
        
        try:
            # 1. Download file from storage
            # Assuming the AI port expects text for now (we'll adapt this for Surya OCR/PDFs later)
            file_bytes = await self.storage.download_file(s3_uri)
            document_content = file_bytes.decode("utf-8", errors="ignore")
            
            # 2. Extract structured data using the AI Port
            products: list[ProductSchema] = await self.ai_gateway.extract_products_from_text(document_content)
            
            # 3. Iterate and publish
            for product in products:
                await self.event_publisher.publish_product_ready(product)
                
            logger.info(f"Successfully processed and published {len(products)} products from {s3_uri}.")
            
        except Exception as e:
            logger.error(f"Critical failure processing {s3_uri}: {str(e)}")
            # 4. Route to DLQ on crash
            await self.event_publisher.publish_dead_letter(
                file_path=s3_uri,
                error_reason=str(e)
            )
            # Re-raise to ensure the caller (Kafka Consumer) doesn't commit the offset
            raise
