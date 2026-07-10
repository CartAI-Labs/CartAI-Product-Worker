import json
import logging
from aiokafka import AIOKafkaProducer
from src.domain.ports import EventPublisherPort
from src.domain.product import ProductSchema

logger = logging.getLogger(__name__)

class KafkaEventPublisher(EventPublisherPort):
    """
    Kafka implementation of the EventPublisherPort.
    Responsible for sending messages to various Kafka topics asynchronously.
    """

    def __init__(self, bootstrap_servers: str) -> None:
        """
        Initializes the Kafka producer configuration but doesn't start the connection yet.
        """
        self.bootstrap_servers = bootstrap_servers
        self._producer: AIOKafkaProducer | None = None

    async def start(self) -> None:
        """
        Starts the AIOKafkaProducer. Must be called during application startup.
        """
        self._producer = AIOKafkaProducer(
            bootstrap_servers=self.bootstrap_servers,
            # Serializes any dictionary to a JSON byte string automatically
            value_serializer=lambda v: json.dumps(v).encode("utf-8")
        )
        await self._producer.start()
        logger.info(f"Kafka producer connected to {self.bootstrap_servers}")

    async def stop(self) -> None:
        """
        Stops the AIOKafkaProducer gracefully. Must be called during shutdown.
        """
        if self._producer:
            await self._producer.stop()
            logger.info("Kafka producer stopped.")

    async def publish_raw_catalog_received(self, file_uri: str) -> None:
        if not self._producer:
            raise RuntimeError("Kafka producer is not started.")
        
        message = {"file_uri": file_uri}
        await self._producer.send_and_wait(topic="catalog.raw", value=message)
        logger.info(f"Published raw catalog event for: {file_uri}")

    async def publish_product_ready(self, product: ProductSchema) -> None:
        if not self._producer:
            raise RuntimeError("Kafka producer is not started.")
        
        # product.model_dump() is the Pydantic v2 way to serialize the object to a dictionary
        await self._producer.send_and_wait(topic="catalog.ready", value=product.model_dump())
        logger.debug(f"Published ready product: {product.sku or product.name}")

    async def publish_dead_letter(self, file_path: str, error_reason: str) -> None:
        if not self._producer:
            raise RuntimeError("Kafka producer is not started.")
        
        message = {
            "file_uri": file_path,
            "error_reason": error_reason
        }
        await self._producer.send_and_wait(topic="catalog.dlq", value=message)
        logger.warning(f"Published DLQ event for: {file_path}")
