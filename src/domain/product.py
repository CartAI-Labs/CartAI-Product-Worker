from typing import Any

from pydantic import BaseModel, Field


class ProductSchema(BaseModel):
    """
    Strict domain model for product extraction.
    LLMs/VLMs must return a JSON that validates against this schema using Instructor.
    """

    # Identification
    sku: str | None = Field(default=None, description="Unique identifier of the product in the catalog (if it exists).")
    name: str = Field(description="Full name of the product.")
    description: str = Field(
        description="A detailed, commercial description of the product highlighting its key features and benefits."
    )

    # Categorization
    category: str = Field(description="Main category the product belongs to.")
    brand: str | None = Field(default=None, description="Brand or manufacturer of the product.")

    # Price
    price: float | None = Field(default=None, description="Numeric price of the product. Extract only the number.")
    currency: str | None = Field(default=None, description="Currency of the price (e.g. 'EUR', 'USD').")

    # Dynamic Data
    attributes: dict[str, Any] = Field(
        default_factory=dict,
        description=(
            "Dictionary for any other technical specification, ingredient, measurement, or variable feature you find."
        ),
    )

    # HITL (Human-In-The-Loop) and Observability metadata
    confidence_score: float = Field(
        description="Score from 0 to 100 indicating your confidence level in the extraction."
    )
    needs_human_review: bool = Field(
        description=(
            "True if the text was illegible, critical data was missing, the product "
            "is ambiguous, or confidence is below 85."
        )
    )
