import logging

import instructor
import litellm
from pydantic import BaseModel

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

    def __init__(self, model_name: str, api_base: str | None = None) -> None:
        self.model_name = model_name
        self.api_base = api_base
        # Instructor "patches" the LiteLLM async completion function
        # to natively support Pydantic response models.
        self.client = instructor.from_litellm(litellm.acompletion)

    async def extract_products_from_text(self, text_content: str) -> list[ProductSchema]:
        """
        Calls the LLM to extract the product catalog.
        """
        logger.info(f"Sending text to LLM ({self.model_name}) for extraction...")

        # Prepare the arguments for LiteLLM
        kwargs = {
            "model": self.model_name,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a master data extraction AI. Extract all products "
                        "from the provided catalog text. Be precise and adhere exactly to the schema."
                    ),
                },
                {"role": "user", "content": text_content},
            ],
            "response_model": ProductListExtraction,
            # If the LLM returns bad JSON, Instructor will automatically retry up to 3 times
            # asking the LLM to fix its own syntax error!
            "max_retries": 3,
        }

        # If we use a local model like Ollama, we pass the custom endpoint
        if self.api_base:
            kwargs["api_base"] = self.api_base

        try:
            # Await the async network call to the LLM
            response: ProductListExtraction = await self.client(**kwargs)
            logger.debug(f"LLM successfully extracted {len(response.products)} products.")
            return response.products

        except Exception as e:
            logger.error(f"LLM extraction failed after retries: {str(e)}")
            raise
