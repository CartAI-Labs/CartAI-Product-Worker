import asyncio
import json
import logging

from aiokafka import AIOKafkaConsumer

from src.application.process_catalog import ProcessCatalogUseCase

logger = logging.getLogger(__name__)


class KafkaBackgroundConsumer:
    """
    Background worker that listens to the raw catalog events and triggers the AI processing.
    """

    def __init__(self, bootstrap_servers: str, use_case: ProcessCatalogUseCase) -> None:
        self.bootstrap_servers = bootstrap_servers
        self.use_case = use_case
        self._consumer: AIOKafkaConsumer | None = None
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        """
        Starts the consumer in a background asyncio Task.
        """
        self._consumer = AIOKafkaConsumer(
            "catalog.raw",
            bootstrap_servers=self.bootstrap_servers,
            group_id="cartai-product-worker-group",
            value_deserializer=lambda m: json.loads(m.decode("utf-8")),
            # Manual commit: We only tell Kafka we are done AFTER the AI finishes successfully.
            enable_auto_commit=False,
            auto_offset_reset="earliest",
        )
        await self._consumer.start()
        logger.info(f"Kafka consumer started. Listening on 'catalog.raw' at {self.bootstrap_servers}")

        # Launch the consumption loop in the background
        self._task = asyncio.create_task(self._consume_loop())

    async def stop(self) -> None:
        """
        Gracefully stops the consumer and the background task.
        """
        if self._task:
            self._task.cancel()
        if self._consumer:
            await self._consumer.stop()
            logger.info("Kafka consumer stopped.")

    async def _consume_loop(self) -> None:
        """
        The infinite loop that polls messages from Kafka.
        """
        if not self._consumer:
            return

        try:
            async for msg in self._consumer:
                payload = msg.value
                file_uri = payload.get("file_uri")

                if not file_uri:
                    logger.error(f"Received invalid message on catalog.raw: {payload}")
                    # Acknowledge the invalid message so we don't get stuck in an infinite loop
                    await self._consumer.commit()
                    continue

                logger.info(f"Received new catalog event for URI: {file_uri}")

                try:
                    # Execute the core business logic (Use Case)
                    await self.use_case.execute(file_uri)

                    # If it succeeded (or caught its own errors and sent to DLQ), we commit.
                    await self._consumer.commit()
                    logger.info(f"Successfully processed and committed event for: {file_uri}")

                except Exception as e:
                    # If an unexpected critical error completely escapes the Use Case, we do NOT commit.
                    # Kafka will keep the offset, meaning the message is safe and will be redelivered.
                    logger.critical(f"Unhandled error in consumer for {file_uri}: {str(e)}")

        except asyncio.CancelledError:
            logger.info("Consumer loop cancelled gracefully during shutdown.")
