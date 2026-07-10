import logging
from src.domain.ports import EventPublisherPort, AiExtractionPort
from src.domain.product import ProductSchema

logger = logging.getLogger(__name__)

class ProcessCatalogUseCase:
    """
    Application Service / Use Case.
    Orchestrates the catalog extraction process, completely decoupled from 
    specific frameworks like FastAPI, Kafka, or LiteLLM.
    """
    
    def __init__(
        self, 
        ai_gateway: AiExtractionPort, 
        event_publisher: EventPublisherPort
    ) -> None:
        """
        Constructor Dependency Injection.
        We expect implementations of our Ports, not concrete classes.
        """
        self.ai_gateway = ai_gateway
        self.event_publisher = event_publisher

    async def execute(self, document_content: str, source_identifier: str) -> None:
        """
        Executes the business logic:
        1. Calls the AI Port to extract products.
        2. Evaluates and publishes them via the Event Publisher Port.
        """
        logger.info(f"Starting product extraction process for {source_identifier}...")
        
        try:
            # 1. Extract structured data using the AI Port
            products: list[ProductSchema] = await self.ai_gateway.extract_products_from_text(document_content)
            
            # 2. Iterate and publish
            for product in products:
                # Java Core will read the 'needs_human_review' boolean, but our job 
                # is to guarantee the product is delivered to the event bus.
                await self.event_publisher.publish_product_ready(product)
                
            logger.info(f"Successfully processed and published {len(products)} products from {source_identifier}.")
            
        except Exception as e:
            logger.error(f"Critical failure processing {source_identifier}: {str(e)}")
            # 3. If extraction crashes, we route to the Dead Letter Queue
            await self.event_publisher.publish_dead_letter(
                file_path=source_identifier,
                error_reason=str(e)
            )
            # Re-raise to ensure the caller (e.g. the Kafka Consumer) knows it failed and doesn't commit the offset
            raise
