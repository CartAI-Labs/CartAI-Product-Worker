from unittest.mock import AsyncMock

import pytest

from src.application.process_catalog import ProcessCatalogUseCase
from src.domain.extraction_result import ExtractionUnitResult
from src.domain.ports import AiExtractionPort, EventPublisherPort, FileStoragePort
from src.domain.product import ProductSchema


def _product(name: str) -> ProductSchema:
    return ProductSchema(name=name, category="Test", confidence_score=95, needs_human_review=False)


def _fake_extraction(units: list[ExtractionUnitResult]):
    async def _gen():
        for unit in units:
            yield unit

    return _gen()


@pytest.mark.asyncio
async def test_process_catalog_success_publishes_all_units():
    """
    Happy path: every unit succeeds, every product gets published, no DLQ.
    """
    mock_ai_gateway = AsyncMock(spec=AiExtractionPort)
    mock_event_publisher = AsyncMock(spec=EventPublisherPort)
    mock_storage = AsyncMock(spec=FileStoragePort)

    s3_uri = "s3://cartai-catalogs-tmp/test.pdf"
    mock_storage.download_file.return_value = b"mocked pdf content"
    mock_ai_gateway.extract_products_from_file.return_value = _fake_extraction(
        [
            ExtractionUnitResult(unit_index=0, total_units=2, products=[_product("P0")]),
            ExtractionUnitResult(unit_index=1, total_units=2, products=[_product("P1")]),
        ]
    )

    use_case = ProcessCatalogUseCase(
        ai_gateway=mock_ai_gateway, event_publisher=mock_event_publisher, storage=mock_storage
    )

    await use_case.execute(s3_uri)

    mock_storage.download_file.assert_called_once_with(s3_uri)
    assert mock_event_publisher.publish_product_ready.call_count == 2
    mock_event_publisher.publish_dead_letter.assert_not_called()


@pytest.mark.asyncio
async def test_process_catalog_total_failure_raises_and_sends_to_dlq():
    """
    Every unit fails: nothing usable was extracted, so this must raise (so the
    Kafka consumer doesn't commit the offset and the message gets redelivered),
    and the failure must still be reported to the DLQ.
    """
    mock_ai_gateway = AsyncMock(spec=AiExtractionPort)
    mock_event_publisher = AsyncMock(spec=EventPublisherPort)
    mock_storage = AsyncMock(spec=FileStoragePort)

    s3_uri = "s3://cartai-catalogs-tmp/broken.pdf"
    mock_storage.download_file.return_value = b"some content"
    mock_ai_gateway.extract_products_from_file.return_value = _fake_extraction(
        [
            ExtractionUnitResult(unit_index=0, total_units=2, error="LLM API Timeout"),
            ExtractionUnitResult(unit_index=1, total_units=2, error="LLM API Timeout"),
        ]
    )

    use_case = ProcessCatalogUseCase(
        ai_gateway=mock_ai_gateway, event_publisher=mock_event_publisher, storage=mock_storage
    )

    with pytest.raises(Exception):
        await use_case.execute(s3_uri)

    mock_event_publisher.publish_dead_letter.assert_called_once()
    assert mock_event_publisher.publish_dead_letter.call_args.kwargs["file_path"] == s3_uri
    mock_event_publisher.publish_product_ready.assert_not_called()


@pytest.mark.asyncio
async def test_process_catalog_partial_failure_does_not_raise():
    """
    Some units succeed, some fail: real products were already published, so
    this must NOT raise (raising would leave the Kafka offset uncommitted and
    redeliver the message, republishing the units that already succeeded).
    It must still publish what succeeded and report the failure to the DLQ.
    """
    mock_ai_gateway = AsyncMock(spec=AiExtractionPort)
    mock_event_publisher = AsyncMock(spec=EventPublisherPort)
    mock_storage = AsyncMock(spec=FileStoragePort)

    s3_uri = "s3://cartai-catalogs-tmp/mostly-fine.pdf"
    mock_storage.download_file.return_value = b"some content"
    mock_ai_gateway.extract_products_from_file.return_value = _fake_extraction(
        [
            ExtractionUnitResult(unit_index=0, total_units=2, products=[_product("P0")]),
            ExtractionUnitResult(unit_index=1, total_units=2, error="litellm.Timeout: Connection timed out"),
        ]
    )

    use_case = ProcessCatalogUseCase(
        ai_gateway=mock_ai_gateway, event_publisher=mock_event_publisher, storage=mock_storage
    )

    await use_case.execute(s3_uri)

    mock_event_publisher.publish_product_ready.assert_called_once_with(_product("P0"))
    mock_event_publisher.publish_dead_letter.assert_called_once()
    assert mock_event_publisher.publish_dead_letter.call_args.kwargs["file_path"] == s3_uri


@pytest.mark.asyncio
async def test_process_catalog_download_failure_raises_and_sends_to_dlq():
    """
    A crash before extraction even starts (e.g. storage unreachable) must
    still raise and DLQ, matching today's behavior for catastrophic failures.
    """
    mock_ai_gateway = AsyncMock(spec=AiExtractionPort)
    mock_event_publisher = AsyncMock(spec=EventPublisherPort)
    mock_storage = AsyncMock(spec=FileStoragePort)

    s3_uri = "s3://cartai-catalogs-tmp/unreachable.pdf"
    error_message = "MinIO connection refused"
    mock_storage.download_file.side_effect = Exception(error_message)

    use_case = ProcessCatalogUseCase(
        ai_gateway=mock_ai_gateway, event_publisher=mock_event_publisher, storage=mock_storage
    )

    with pytest.raises(Exception, match=error_message):
        await use_case.execute(s3_uri)

    mock_event_publisher.publish_dead_letter.assert_called_once_with(file_path=s3_uri, error_reason=error_message)
    mock_ai_gateway.extract_products_from_file.assert_not_called()
    mock_event_publisher.publish_product_ready.assert_not_called()
