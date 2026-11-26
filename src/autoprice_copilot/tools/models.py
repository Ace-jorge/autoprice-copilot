"""Inputs and outputs of the tools, and the structured error the LLM sees.

Field descriptions are written for the LLM: they become the JSON schema of each tool.
Validation rules are not duplicated here; inputs are turned into ``CarFeatures``, so
the shared schema stays the single source of truth.
"""

from typing import Literal, Self, TypeAlias

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from autoprice_copilot.pricing.base import PriceEstimate
from autoprice_copilot.rag.base import RetrievedChunk
from autoprice_copilot.schema import MIN_YEAR, CarListing, Currency, NonEmptyStr, Transmission

ErrorCode = Literal[
    "invalid_input",
    "price_model_unavailable",
    "docs_unavailable",
    "unknown_tool",
    "tool_round_limit",
]

ESTIMATE_PRICE_TOOL_NAME = "estimate_price"
SEARCH_SIMILAR_LISTINGS_TOOL_NAME = "search_similar_listings"
SEARCH_DOCS_TOOL_NAME = "search_docs"

# agent/ and mcp_server/ import the type from here, not from rag/.
DocumentSource: TypeAlias = RetrievedChunk

MAKE_DESCRIPTION = "Car brand, e.g. Toyota, Honda, Ford."
MODEL_DESCRIPTION = "Car model as the user said it, e.g. Camry, Civic, F-150, Highlander SE."
YEAR_DESCRIPTION = "Model year, e.g. 2018."
MILEAGE_DESCRIPTION = (
    "Mileage in kilometers. If the user gives miles, convert them (1 mile = 1.609 km)."
)
TRANSMISSION_DESCRIPTION = "Transmission: manual, automatic or other."


class ToolError(BaseModel):
    """A tool failure the LLM can read and explain, instead of a traceback."""

    model_config = ConfigDict(frozen=True)

    error_code: ErrorCode
    message: str

    @classmethod
    def from_validation_error(cls, error: ValidationError) -> Self:
        """Summarize which fields are wrong and why, in one line per field."""
        problems = "; ".join(
            f"{_field_path(detail['loc'])}: {detail['msg']}" for detail in error.errors()
        )
        return cls(error_code="invalid_input", message=f"Invalid arguments. {problems}")


def _field_path(location: tuple[int | str, ...]) -> str:
    return ".".join(str(part) for part in location) or "input"


class EstimatePriceInput(BaseModel):
    """Arguments of ``estimate_price``. Every field exists in ``CarFeatures``."""

    make: str = Field(description=MAKE_DESCRIPTION)
    model: str = Field(description=MODEL_DESCRIPTION)
    year: int = Field(description=YEAR_DESCRIPTION)
    mileage_km: int = Field(description=MILEAGE_DESCRIPTION)
    transmission: Transmission = Field(description=TRANSMISSION_DESCRIPTION)
    fuel_type: str | None = Field(
        default=None,
        description="Fuel type in English, lowercase, e.g. gasoline, diesel, hybrid. "
        "Leave it out if the user did not say it.",
    )


class SimilarListingsInput(BaseModel):
    """Arguments of ``search_similar_listings``."""

    make: NonEmptyStr = Field(description=MAKE_DESCRIPTION)
    model: NonEmptyStr = Field(description=MODEL_DESCRIPTION)
    year: int = Field(ge=MIN_YEAR, description=YEAR_DESCRIPTION)
    mileage_km: int | None = Field(
        default=None, ge=0, description=f"{MILEAGE_DESCRIPTION} Optional: sorts by closeness."
    )
    transmission: Transmission | None = Field(
        default=None, description=f"{TRANSMISSION_DESCRIPTION} Optional filter."
    )


class PriceEstimateResult(PriceEstimate):
    """The price model's estimate plus a note the LLM must pass on to the user."""

    data_note: str | None = None


class SimilarListingsResult(BaseModel):
    """The closest listings, plus the size and median price of all matches."""

    model_config = ConfigDict(frozen=True)

    total_matches: int = Field(ge=0)
    median_price: float | None
    currency: Currency | None
    listings: list[CarListing]


class SearchDocsInput(BaseModel):
    """Arguments of ``search_docs``."""

    query: NonEmptyStr = Field(
        description="The user's question rewritten as a short search query, in Spanish."
    )


class SearchDocsResult(BaseModel):
    """Document fragments relevant to a query, or ``found=False`` with a note for the LLM."""

    model_config = ConfigDict(frozen=True)

    found: bool
    sources: list[DocumentSource]
    note: str | None = None
