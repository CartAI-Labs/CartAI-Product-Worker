import asyncio
from unittest.mock import AsyncMock

import fitz
import pytest

from src.domain.extraction_result import ExtractionUnitResult
from src.domain.product import ProductSchema
from src.infrastructure.ai_adapter import LiteLLMAdapter, ProductListExtraction


def _make_single_page_pdf() -> bytes:
    doc = fitz.open()
    doc.new_page()
    return doc.tobytes()


def _make_pdf_with_pages(page_count: int) -> bytes:
    doc = fitz.open()
    for _ in range(page_count):
        doc.new_page()
    return doc.tobytes()


async def _collect(adapter: LiteLLMAdapter, file_bytes: bytes, mime_type: str) -> list[ExtractionUnitResult]:
    return [unit async for unit in adapter.extract_products_from_file(file_bytes, mime_type)]


@pytest.mark.asyncio
async def test_extract_products_from_file_renders_pdf_as_image():
    """
    PDF bytes must never be UTF-8 decoded and sent as text: that produces
    garbage the VLM cannot read. Each page must be rendered to a PNG image
    instead, same as the native image/* path.
    """
    adapter = LiteLLMAdapter(model_name="ollama/qwen2.5vl:3b", allowed_mime_types={"application/pdf"})
    dummy_product = ProductSchema(name="Test", category="Test", confidence_score=90, needs_human_review=False)
    adapter.client.chat.completions.create = AsyncMock(return_value=ProductListExtraction(products=[dummy_product]))

    await _collect(adapter, _make_single_page_pdf(), "application/pdf")

    call_kwargs = adapter.client.chat.completions.create.call_args.kwargs
    user_message = call_kwargs["messages"][1]

    assert isinstance(user_message["content"], list)
    assert user_message["content"][0]["type"] == "image_url"
    assert user_message["content"][0]["image_url"]["url"].startswith("data:image/png;base64,")


@pytest.mark.asyncio
async def test_extract_products_from_file_processes_pdf_pages_separately():
    """
    A multi-page PDF must be split into one PNG per page and sent as one LLM
    call per page, not bundled into a single request: bundling all pages
    scales the prompt token count linearly with page count and overflows the
    model's context window on large catalogs (e.g. an 82-page brochure).
    """
    adapter = LiteLLMAdapter(model_name="ollama/qwen2.5vl:3b", allowed_mime_types={"application/pdf"})
    products_per_call = [
        ProductListExtraction(
            products=[ProductSchema(name=f"P{i}", category="Test", confidence_score=90, needs_human_review=False)]
        )
        for i in range(3)
    ]
    adapter.client.chat.completions.create = AsyncMock(side_effect=products_per_call)

    results = await _collect(adapter, _make_pdf_with_pages(3), "application/pdf")

    assert adapter.client.chat.completions.create.call_count == 3
    for call in adapter.client.chat.completions.create.call_args_list:
        user_content = call.kwargs["messages"][1]["content"]
        assert isinstance(user_content, list)
        assert len(user_content) == 1
        assert user_content[0]["type"] == "image_url"

    # asyncio.as_completed doesn't guarantee submission order, so compare as sets.
    assert {unit.unit_index for unit in results} == {0, 1, 2}
    assert all(unit.total_units == 3 and unit.error is None for unit in results)
    assert {p.name for unit in results for p in unit.products} == {"P0", "P1", "P2"}


@pytest.mark.asyncio
async def test_extract_products_from_file_limits_pdf_page_concurrency():
    """
    PDF pages must run concurrently but capped by max_concurrent_pages, so a
    large catalog doesn't fire dozens of simultaneous requests at the local
    Ollama instance.
    """
    adapter = LiteLLMAdapter(
        model_name="ollama/qwen2.5vl:3b",
        allowed_mime_types={"application/pdf"},
        max_concurrent_pages=2,
    )

    active = 0
    max_active = 0
    lock = asyncio.Lock()

    async def fake_create(**kwargs: object) -> ProductListExtraction:
        nonlocal active, max_active
        async with lock:
            active += 1
            max_active = max(max_active, active)
        await asyncio.sleep(0.01)
        async with lock:
            active -= 1
        return ProductListExtraction(products=[])

    adapter.client.chat.completions.create = AsyncMock(side_effect=fake_create)

    await _collect(adapter, _make_pdf_with_pages(6), "application/pdf")

    assert max_active == 2


@pytest.mark.asyncio
async def test_extract_products_from_file_isolates_page_failures():
    """
    One page failing (timeout, invalid JSON, repetition loop, whatever) must
    not abort the other pages: a single bad page in an 82-page brochure
    should not throw away the other 81 that succeeded.
    """
    adapter = LiteLLMAdapter(model_name="ollama/qwen2.5vl:3b", allowed_mime_types={"application/pdf"})
    good_product = ProductSchema(name="Good", category="Test", confidence_score=90, needs_human_review=False)

    async def fake_create(**kwargs: object) -> ProductListExtraction:
        # The failing page is identified by its content, not call order, since
        # as_completed doesn't preserve submission order.
        content = kwargs["messages"][1]["content"][0]["image_url"]["url"]
        if content.endswith("BADPAGE"):
            raise RuntimeError("litellm.Timeout: Connection timed out")
        return ProductListExtraction(products=[good_product])

    adapter.client.chat.completions.create = AsyncMock(side_effect=fake_create)

    def fake_render(_file_bytes: bytes) -> list[dict[str, object]]:
        return [
            {"type": "image_url", "image_url": {"url": "data:image/png;base64,OK0"}},
            {"type": "image_url", "image_url": {"url": "data:image/png;base64,BADPAGE"}},
            {"type": "image_url", "image_url": {"url": "data:image/png;base64,OK1"}},
        ]

    adapter._render_pdf_pages = fake_render  # type: ignore[method-assign]

    results = await _collect(adapter, b"unused", "application/pdf")

    assert len(results) == 3
    failed = [unit for unit in results if unit.error is not None]
    succeeded = [unit for unit in results if unit.error is None]
    assert len(failed) == 1
    assert "Timeout" in failed[0].error
    assert failed[0].products == []
    assert len(succeeded) == 2
    assert all(unit.products == [good_product] for unit in succeeded)


@pytest.mark.asyncio
async def test_extract_products_from_file_yields_single_unit_for_image():
    """
    Non-PDF inputs (a plain image) must still yield exactly one unit, so the
    use case's per-unit consumption loop works the same regardless of mime type.
    """
    adapter = LiteLLMAdapter(model_name="ollama/qwen2.5vl:3b", allowed_mime_types={"image/png"})
    dummy_product = ProductSchema(name="Test", category="Test", confidence_score=90, needs_human_review=False)
    adapter.client.chat.completions.create = AsyncMock(return_value=ProductListExtraction(products=[dummy_product]))

    results = await _collect(adapter, b"fake-png-bytes", "image/png")

    assert len(results) == 1
    assert results[0].unit_index == 0
    assert results[0].total_units == 1
    assert results[0].error is None
    assert results[0].products == [dummy_product]
