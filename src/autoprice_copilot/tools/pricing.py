"""The ``estimate_price`` tool. Depends only on the ``PriceModel`` port."""

from pydantic import ValidationError

from autoprice_copilot.pricing.base import PriceModel, PriceModelNotAvailableError
from autoprice_copilot.schema import CarFeatures
from autoprice_copilot.tools.models import EstimatePriceInput, PriceEstimateResult, ToolError

US_PROXY_NOTE = (
    "Estimates come from US used-car listings in USD, used as a reference for the Mexican market."
)


def estimate_price(
    price_model: PriceModel, request: EstimatePriceInput
) -> PriceEstimateResult | ToolError:
    """Estimate the price of a car, or explain why it cannot be estimated."""
    try:
        features = _to_features(request)
    except ValidationError as error:
        return ToolError.from_validation_error(error)
    try:
        estimate = price_model.estimate(features)
    except (NotImplementedError, PriceModelNotAvailableError) as error:
        return ToolError(error_code="price_model_unavailable", message=str(error))
    note = US_PROXY_NOTE if estimate.currency == "USD" else None
    return PriceEstimateResult(**estimate.model_dump(), data_note=note)


def _to_features(request: EstimatePriceInput) -> CarFeatures:
    """Apply the shared schema rules; the dataset stores fuel types in lowercase English."""
    fuel_type = request.fuel_type.strip().lower() if request.fuel_type else None
    return CarFeatures(**request.model_dump(exclude={"fuel_type"}), fuel_type=fuel_type)
