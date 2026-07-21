from pydantic import BaseModel, Field

from src.domain.product import ProductSchema


class ExtractionUnitResult(BaseModel):
    """
    Result of extracting a single unit of a file (one PDF page, or the whole
    file for non-paginated formats). One failed unit must never take down the
    others: a failure is represented here, not raised.
    """

    unit_index: int
    total_units: int
    products: list[ProductSchema] = Field(default_factory=list)
    error: str | None = None
