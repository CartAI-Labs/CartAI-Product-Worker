from unittest.mock import AsyncMock

import pytest

from src.application.process_catalog import ProcessCatalogUseCase
from src.domain.ports import AiExtractionPort, EventPublisherPort, FileStoragePort
from src.domain.product import ProductSchema


# pytest-asyncio needs this mark to tell the framework the test is an async coroutine
@pytest.mark.asyncio
async def test_process_catalog_success():
    """
    Tests the happy path: Download -> AI Extract -> Publish Ready Event
    """
    # 1. Arrange (Setup the Mocks, equivalent to Mockito.mock(Class.class))
    # We use AsyncMock because the methods in our Ports are defined as 'async def'
    mock_ai_gateway = AsyncMock(spec=AiExtractionPort)
    mock_event_publisher = AsyncMock(spec=EventPublisherPort)
    mock_storage = AsyncMock(spec=FileStoragePort)

    # Prepare dummy data
    s3_uri = "s3://cartai-catalogs-tmp/test.pdf"
    dummy_file_bytes = b"mocked pdf content"
    dummy_product = ProductSchema(
        name="Test Product",
        description="A great product",
        price=10.99,
        category="Test",
        confidence_score=0.95,
        needs_human_review=False,
    )

    # Configure mock behaviors (equivalent to Mockito.when(mock.method()).thenReturn(value))
    mock_storage.download_file.return_value = dummy_file_bytes
    mock_ai_gateway.extract_products_from_text.return_value = [dummy_product]

    # Instantiate the Use Case injecting the mocks
    use_case = ProcessCatalogUseCase(
        ai_gateway=mock_ai_gateway, event_publisher=mock_event_publisher, storage=mock_storage
    )

    # 2. Act (Execute the method under test)
    await use_case.execute(s3_uri)

    # 3. Assert (Verify the behavior, equivalent to Mockito.verify(mock).method())
    mock_storage.download_file.assert_called_once_with(s3_uri)
    mock_ai_gateway.extract_products_from_text.assert_called_once_with("mocked pdf content")
    mock_event_publisher.publish_product_ready.assert_called_once_with(dummy_product)

    # Ensure DLQ was NOT called in a success scenario
    mock_event_publisher.publish_dead_letter.assert_not_called()


@pytest.mark.asyncio
async def test_process_catalog_fails_and_sends_to_dlq():
    """
    Tests the error path: If AI extraction crashes, it must send to DLQ and re-raise.
    """
    mock_ai_gateway = AsyncMock(spec=AiExtractionPort)
    mock_event_publisher = AsyncMock(spec=EventPublisherPort)
    mock_storage = AsyncMock(spec=FileStoragePort)

    s3_uri = "s3://cartai-catalogs-tmp/broken.pdf"
    mock_storage.download_file.return_value = b"some content"

    # Force the AI mock to throw an exception (equivalent to Mockito.when(mock).thenThrow(Exception))
    error_message = "LLM API Timeout"
    mock_ai_gateway.extract_products_from_text.side_effect = Exception(error_message)

    use_case = ProcessCatalogUseCase(
        ai_gateway=mock_ai_gateway, event_publisher=mock_event_publisher, storage=mock_storage
    )

    # Act & Assert (equivalent to JUnit assertThrows())
    with pytest.raises(Exception, match=error_message):
        await use_case.execute(s3_uri)

    # Verify DLQ was called with the exact error message
    mock_event_publisher.publish_dead_letter.assert_called_once_with(file_path=s3_uri, error_reason=error_message)
    # Ensure it didn't try to publish a ready product because it crashed before
    mock_event_publisher.publish_product_ready.assert_not_called()
