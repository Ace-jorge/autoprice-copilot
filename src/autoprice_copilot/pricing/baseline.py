"""Baseline price model: gradient boosting on the log of the price (scikit-learn).

Trained with ``CarListing`` rows (X = car features, y = price). The price range is
empirical: quantiles of out-of-fold residuals measured during training. The model is
saved with ``joblib`` (pickle), so only load files created by
``scripts/train_price_model.py`` on your own machine: loading a pickle can run code.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
from pydantic import BaseModel, ConfigDict
from sklearn.compose import ColumnTransformer, TransformedTargetRegressor
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import KFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OrdinalEncoder

from autoprice_copilot.pricing.base import PriceEstimate, PriceModelNotAvailableError
from autoprice_copilot.schema import CarFeatures, CarListing, Currency

MODEL_NAME = "baseline-hist-gradient-boosting"
CATEGORICAL_FEATURES = ("make", "model", "transmission", "fuel_type")
NUMERIC_FEATURES = ("year", "mileage_km")
FEATURE_COLUMNS = CATEGORICAL_FEATURES + NUMERIC_FEATURES
# HistGradientBoosting accepts at most max_bins (255 by default) categories per feature;
# rarer values are grouped into one "infrequent" category.
MAX_CATEGORIES = 255
CV_FOLDS = 5
RANDOM_STATE = 42
# The range covers roughly the central 80% of out-of-fold errors.
LOWER_RESIDUAL_QUANTILE = 0.10
UPPER_RESIDUAL_QUANTILE = 0.90
TRAINING_INSTRUCTIONS = (
    "Run: uv run python scripts/download_data.py and then "
    "uv run python scripts/train_price_model.py"
)


class BaselineMetrics(BaseModel):
    """Quality of the baseline on held-out listings, in the training currency."""

    model_config = ConfigDict(frozen=True)

    mae: float
    r2: float
    median_baseline_mae: float
    range_coverage: float
    train_rows: int
    validation_rows: int


@dataclass(frozen=True)
class BaselinePriceModel:
    """Baseline implementation of the ``PriceModel`` port. Build it with ``train`` or ``load``."""

    pipeline: TransformedTargetRegressor
    currency: Currency
    lower_log_residual: float
    upper_log_residual: float
    training_sources: tuple[str, ...]
    dataset_revision: str
    sklearn_version: str
    model_name: str = MODEL_NAME

    @classmethod
    def train(cls, listings: Sequence[CarListing], dataset_revision: str) -> BaselinePriceModel:
        """Fit the model on ``listings`` and measure the price range from out-of-fold errors."""
        currency = _check_training_data(listings)
        features = _to_frame(listings)
        prices = _prices(listings)
        folds = KFold(n_splits=CV_FOLDS, shuffle=True, random_state=RANDOM_STATE)
        out_of_fold = cross_val_predict(_build_pipeline(), features, prices, cv=folds)
        log_residuals = np.log(prices) - np.log(out_of_fold)
        lower, upper = np.quantile(
            log_residuals, [LOWER_RESIDUAL_QUANTILE, UPPER_RESIDUAL_QUANTILE]
        )
        pipeline = _build_pipeline().fit(features, prices)
        return cls(
            pipeline=pipeline,
            currency=currency,
            lower_log_residual=float(lower),
            upper_log_residual=float(upper),
            training_sources=tuple(sorted({listing.source for listing in listings})),
            dataset_revision=dataset_revision,
            sklearn_version=sklearn.__version__,
        )

    def estimate(self, features: CarFeatures) -> PriceEstimate:
        """Estimate the price of one car, with a range in the training currency."""
        return self._estimate_many([features])[0]

    def evaluate(
        self, train_listings: Sequence[CarListing], validation_listings: Sequence[CarListing]
    ) -> BaselineMetrics:
        """Measure MAE, R² and range coverage on validation, against a median baseline.

        The median baseline is fitted on ``train_listings`` only, so the comparison
        does not leak validation prices.
        """
        actual = _prices(validation_listings)
        estimates = self._estimate_many(validation_listings)
        predicted = np.array([estimate.estimated_price for estimate in estimates])
        in_range = [
            estimate.min_price <= price <= estimate.max_price
            for estimate, price in zip(estimates, actual, strict=True)
        ]
        median_model = DummyRegressor(strategy="median").fit(
            _to_frame(train_listings), _prices(train_listings)
        )
        median_predicted = median_model.predict(_to_frame(validation_listings))
        return BaselineMetrics(
            mae=float(mean_absolute_error(actual, predicted)),
            r2=float(r2_score(actual, predicted)),
            median_baseline_mae=float(mean_absolute_error(actual, median_predicted)),
            range_coverage=float(np.mean(in_range)),
            train_rows=len(train_listings),
            validation_rows=len(validation_listings),
        )

    def save(self, path: Path) -> None:
        """Save the model and its metadata to ``path`` (joblib/pickle)."""
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self._to_artifact(), path)

    @classmethod
    def load(cls, path: Path) -> BaselinePriceModel:
        """Load a model saved by ``save``. Only load files you created yourself."""
        if not path.is_file():
            raise PriceModelNotAvailableError(f"No price model at {path}. {TRAINING_INSTRUCTIONS}")
        artifact = joblib.load(path)
        expected_keys = {field.name for field in fields(cls)}
        if not isinstance(artifact, dict) or set(artifact) != expected_keys:
            raise PriceModelNotAvailableError(
                f"{path} is not a baseline price model. {TRAINING_INSTRUCTIONS}"
            )
        if not isinstance(artifact["pipeline"], TransformedTargetRegressor):
            raise PriceModelNotAvailableError(
                f"{path} does not contain a trained pipeline. {TRAINING_INSTRUCTIONS}"
            )
        return cls(**artifact)

    def _to_artifact(self) -> dict[str, Any]:
        return {field.name: getattr(self, field.name) for field in fields(self)}

    def _estimate_many(self, features: Sequence[CarFeatures]) -> list[PriceEstimate]:
        predicted = self.pipeline.predict(_to_frame(features))
        return [self._to_estimate(float(price)) for price in predicted]

    def _to_estimate(self, predicted: float) -> PriceEstimate:
        # min/max keep the estimate inside the range even if a quantile has the "wrong" sign.
        return PriceEstimate(
            estimated_price=predicted,
            min_price=min(predicted, predicted * math.exp(self.lower_log_residual)),
            max_price=max(predicted, predicted * math.exp(self.upper_log_residual)),
            currency=self.currency,
            model_name=self.model_name,
        )


def _check_training_data(listings: Sequence[CarListing]) -> Currency:
    """Fail early with a clear message instead of a cryptic scikit-learn error."""
    if len(listings) < CV_FOLDS:
        raise ValueError(f"Need at least {CV_FOLDS} listings to train, got {len(listings)}")
    currencies = {listing.currency for listing in listings}
    if len(currencies) != 1:
        raise ValueError(f"All listings must share one currency, got {sorted(currencies)}")
    return currencies.pop()


def _build_pipeline() -> TransformedTargetRegressor:
    """Ordinal-encode categoricals, pass numerics through, and fit on log(price)."""
    encoder = OrdinalEncoder(
        handle_unknown="use_encoded_value",
        unknown_value=np.nan,
        encoded_missing_value=np.nan,
        max_categories=MAX_CATEGORIES,
    )
    columns = ColumnTransformer(
        [
            ("categorical", encoder, list(CATEGORICAL_FEATURES)),
            ("numeric", "passthrough", list(NUMERIC_FEATURES)),
        ]
    )
    # The ColumnTransformer outputs the categorical columns first.
    regressor = HistGradientBoostingRegressor(
        categorical_features=list(range(len(CATEGORICAL_FEATURES))),
        random_state=RANDOM_STATE,
    )
    return TransformedTargetRegressor(
        regressor=Pipeline([("columns", columns), ("regressor", regressor)]),
        func=np.log,
        inverse_func=np.exp,
    )


def _to_frame(features: Sequence[CarFeatures]) -> pd.DataFrame:
    """Only the model's feature columns, so a ``CarListing`` never leaks its price."""
    return pd.DataFrame(
        {column: [getattr(item, column) for item in features] for column in FEATURE_COLUMNS}
    )


def _prices(listings: Sequence[CarListing]) -> np.ndarray:
    return np.array([listing.price for listing in listings], dtype=float)
