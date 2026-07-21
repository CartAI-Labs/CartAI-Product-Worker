import asyncio
import base64
import logging
from typing import AsyncIterator

import fitz
import instructor
import litellm
from pydantic import BaseModel

from src.domain.extraction_result import ExtractionUnitResult
from src.domain.ports import AiExtractionPort
from src.domain.product import ProductSchema

logger = logging.getLogger(__name__)


class ProductListExtraction(BaseModel):
    """
    Wrapper model to help the LLM understand it needs to return a list of products,
    not just one. Instructor works best with a single root object.
    """

    products: list[ProductSchema]


class LiteLLMAdapter(AiExtractionPort):
    """
    LiteLLM & Instructor implementation of the AiExtractionPort.
    """

    def __init__(
        self,
        model_name: str,
        allowed_mime_types: set[str],
        api_base: str | None = None,
        num_ctx: int | None = None,
        max_concurrent_pages: int = 4,
    ) -> None:
        self.model_name = model_name
        self.allowed_mime_types = allowed_mime_types
        self.api_base = api_base
        self.num_ctx = num_ctx
        self.max_concurrent_pages = max_concurrent_pages
        # Instructor "patches" the LiteLLM async completion function
        # to natively support Pydantic response models. We use JSON mode for better local LLM support.
        self.client = instructor.from_litellm(litellm.acompletion, mode=instructor.Mode.JSON)

    @staticmethod
    def _render_pdf_pages(file_bytes: bytes) -> list[dict[str, object]]:
        """
        Renders every PDF page to its own PNG image content block. The VLM has
        no PDF parser, so raw PDF bytes must never be sent as text.
        """
        pages: list[dict[str, object]] = []
        with fitz.open(stream=file_bytes, filetype="pdf") as doc:
            for page in doc:
                png_bytes = page.get_pixmap().tobytes("png")
                base64_data = base64.b64encode(png_bytes).decode("utf-8")
                pages.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{base64_data}"}})
        return pages

    async def _call_llm(self, user_content: str | list[dict[str, object]]) -> list[ProductSchema]:
        """
        Sends a single extraction request to the LLM and returns the products it found.
        """
        kwargs = {
            "model": self.model_name,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a master data extraction AI. Extract all products "
                        "from the provided catalog image or text. Be precise and adhere exactly to the schema."
                    ),
                },
                {"role": "user", "content": user_content},
            ],
            "response_model": ProductListExtraction,
            # If the LLM returns bad JSON, Instructor will automatically retry up to 3 times
            # asking the LLM to fix its own syntax error!
            "max_retries": 3,
        }

        # If we use a local model like Ollama, we pass the custom endpoint
        if self.api_base:
            kwargs["api_base"] = self.api_base

        # Ollama defaults to a 4096-token context window, which the base64-encoded
        # image plus the Instructor JSON schema can easily exceed.
        if self.model_name.startswith("ollama/") and self.num_ctx:
            kwargs["num_ctx"] = self.num_ctx

        try:
            # Await the async network call to the LLM
            response: ProductListExtraction = await self.client.chat.completions.create(**kwargs)
            logger.debug(f"LLM successfully extracted {len(response.products)} products.")
            return response.products

        except Exception as e:
            logger.error(f"LLM extraction failed after retries: {str(e)}")
            raise

    async def extract_products_from_file(
        self, file_bytes: bytes, mime_type: str
    ) -> AsyncIterator[ExtractionUnitResult]:
        """
        Calls the LLM to extract the product catalog, supporting both images and text.
        Yields one result per unit as it completes; a failed unit is reported
        via ExtractionUnitResult.error, never raised, so it can't take down
        the others.
        """
        if mime_type not in self.allowed_mime_types:
            error_msg = f"Unsupported MIME type: {mime_type}. Allowed types: {', '.join(self.allowed_mime_types)}"
            logger.error(error_msg)
            raise ValueError(error_msg)

        logger.info(f"Sending file ({mime_type}) to LLM ({self.model_name}) for extraction...")

        if mime_type == "application/pdf":
            # Every page is sent as its own request: bundling all pages into one
            # message scales the prompt token count with page count and overflows
            # the context window on large catalogs. Concurrency is capped so a
            # large catalog doesn't fire dozens of simultaneous requests at once.
            pages = self._render_pdf_pages(file_bytes)
            total_units = len(pages)
            semaphore = asyncio.Semaphore(self.max_concurrent_pages)

            async def _call_page(unit_index: int, page_content: dict[str, object]) -> ExtractionUnitResult:
                async with semaphore:
                    try:
                        products = await self._call_llm([page_content])
                        return ExtractionUnitResult(unit_index=unit_index, total_units=total_units, products=products)
                    except Exception as e:
                        return ExtractionUnitResult(unit_index=unit_index, total_units=total_units, error=str(e))

            for coro in asyncio.as_completed([_call_page(i, p) for i, p in enumerate(pages)]):
                yield await coro
            return

        user_content: str | list[dict[str, object]]
        if mime_type.startswith("image/"):
            base64_data = base64.b64encode(file_bytes).decode("utf-8")
            user_content = [{"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{base64_data}"}}]
        else:
            user_content = file_bytes.decode("utf-8", errors="ignore")

        try:
            products = await self._call_llm(user_content)
            yield ExtractionUnitResult(unit_index=0, total_units=1, products=products)
        except Exception as e:
            yield ExtractionUnitResult(unit_index=0, total_units=1, error=str(e))
