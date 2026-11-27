"""Data schema shared between AutoPrice Copilot and AutoPrice Radar.

The whole application works only with these models, never with raw dataset
columns. Each data source gets its own mapping into ``CarListing``; source
quirks (e.g. miles to km, raw transmission labels) are handled in that
mapping, not here. This module only validates the final, normalized shape.

``CarFeatures`` is what is known about a car *without* its price (the input of
a price model). ``CarListing`` is a real listing: the same features plus the
asking price. Because ``CarListing`` inherits from ``CarFeatures``, a listing
can be passed anywhere features are expected.
"""

import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

MIN_YEAR = 1900

NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

Transmission = Literal["manual", "automatic", "other"]
Currency = Literal["USD", "MXN"]


class CarFeatures(BaseModel):
    """What is known about a car without knowing its price."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    make: NonEmptyStr
    model: NonEmptyStr
    version: str | None = None
    year: int
    mileage_km: int = Field(ge=0)
    transmission: Transmission
    fuel_type: str | None = None
    city: str | None = None
    cosmetic_condition: str | None = None

    @field_validator("version", "fuel_type", "city", "cosmetic_condition", mode="before")
    @classmethod
    def _blank_to_none(cls, value: Any) -> Any:
        """Treat empty or whitespace-only optional strings as missing data."""
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("year")
    @classmethod
    def _check_year(cls, value: int) -> int:
        """Accept years from MIN_YEAR up to next year (next model year is sold early)."""
        max_year = datetime.date.today().year + 1
        if not MIN_YEAR <= value <= max_year:
            raise ValueError(f"year must be between {MIN_YEAR} and {max_year}")
        return value


class CarListing(CarFeatures):
    """A used-car listing in the project's normalized schema: features plus price."""

    price: float = Field(gt=0, allow_inf_nan=False)
    currency: Currency
    source: NonEmptyStr
