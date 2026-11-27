"""The price model port: the contract every price model implementation follows."""

from typing import Protocol, Self, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, model_validator

from autoprice_copilot.schema import CarFeatures, Currency, NonEmptyStr


class PriceModelNotAvailableError(RuntimeError):
    """Raised when a price model cannot be loaded (for example, it was never trained)."""


class PriceEstimate(BaseModel):
    """An estimated price with a plausible range, in the currency of the training data."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    estimated_price: float = Field(gt=0, allow_inf_nan=False)
    min_price: float = Field(gt=0, allow_inf_nan=False)
    max_price: float = Field(gt=0, allow_inf_nan=False)
    currency: Currency
    model_name: NonEmptyStr

    @model_validator(mode="after")
    def _check_range_contains_estimate(self) -> Self:
        """The range must contain the estimate: min <= estimated <= max."""
        if not self.min_price <= self.estimated_price <= self.max_price:
            raise ValueError("expected min_price <= estimated_price <= max_price")
        return self


@runtime_checkable
class PriceModel(Protocol):
    """Estimates the price of a car from its features.

    Implementations that are not connected yet raise ``NotImplementedError`` from
    ``estimate``. A ``CarListing`` is also a ``CarFeatures``, so a real listing can
    be estimated to compare the estimate with its asking price.
    """

    def estimate(self, features: CarFeatures) -> PriceEstimate:
        """Return the estimated price and range for ``features``."""
        ...
