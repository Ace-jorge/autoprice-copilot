"""Tests for the baseline price model contract (trained on the offline sample)."""

import math
from collections.abc import Callable
from pathlib import Path

import joblib
import pytest

from autoprice_copilot.pricing.base import PriceModel, PriceModelNotAvailableError
from autoprice_copilot.pricing.baseline import CV_FOLDS, MODEL_NAME, BaselinePriceModel
from autoprice_copilot.schema import CarFeatures, CarListing


def unseen_car() -> CarFeatures:
    return CarFeatures(
        make="Lada",
        model="Niva Legend",
        year=2020,
        mileage_km=30_000,
        transmission="manual",
        fuel_type=None,
    )


def test_baseline_implements_the_price_model_port(trained_baseline: BaselinePriceModel) -> None:
    assert isinstance(trained_baseline, PriceModel)


def test_estimate_returns_positive_price_inside_its_range(
    trained_baseline: BaselinePriceModel, sample_listings: list[CarListing]
) -> None:
    estimate = trained_baseline.estimate(sample_listings[0])

    assert 0 < estimate.min_price <= estimate.estimated_price <= estimate.max_price
    assert estimate.model_name == MODEL_NAME


def test_estimate_price_returns_range_in_training_currency(
    trained_baseline: BaselinePriceModel,
) -> None:
    assert trained_baseline.estimate(unseen_car()).currency == "USD"


def test_estimate_of_listing_matches_estimate_of_its_features(
    trained_baseline: BaselinePriceModel, sample_listings: list[CarListing]
) -> None:
    listing = sample_listings[3]
    features = CarFeatures.model_validate(
        listing.model_dump(exclude={"price", "currency", "source"})
    )

    assert trained_baseline.estimate(listing) == trained_baseline.estimate(features)


def test_estimate_handles_unseen_make_model_and_missing_fuel(
    trained_baseline: BaselinePriceModel,
) -> None:
    estimate = trained_baseline.estimate(unseen_car())

    assert estimate.estimated_price > 0


def test_train_rejects_mixed_currencies(sample_listings: list[CarListing]) -> None:
    in_pesos = sample_listings[0].model_copy(update={"currency": "MXN"})

    with pytest.raises(ValueError, match="one currency"):
        BaselinePriceModel.train([*sample_listings, in_pesos], dataset_revision="test")


def test_train_rejects_fewer_rows_than_folds(sample_listings: list[CarListing]) -> None:
    with pytest.raises(ValueError, match=f"at least {CV_FOLDS}"):
        BaselinePriceModel.train(sample_listings[: CV_FOLDS - 1], dataset_revision="test")


def test_train_records_source_revision_and_sklearn_version(
    trained_baseline: BaselinePriceModel,
) -> None:
    assert trained_baseline.training_sources == ("vumichien/kagglex-cohort4",)
    assert trained_baseline.dataset_revision == "test-revision"
    assert trained_baseline.sklearn_version


def test_evaluate_returns_finite_metrics_and_coverage_share(
    trained_baseline: BaselinePriceModel, sample_listings: list[CarListing]
) -> None:
    metrics = trained_baseline.evaluate(sample_listings[:20], sample_listings[20:])

    assert all(
        math.isfinite(value) for value in (metrics.mae, metrics.r2, metrics.median_baseline_mae)
    )
    assert 0 <= metrics.range_coverage <= 1
    assert (metrics.train_rows, metrics.validation_rows) == (20, 10)


def test_saved_model_loads_and_gives_the_same_estimate(
    tmp_path: Path, trained_baseline: BaselinePriceModel
) -> None:
    path = tmp_path / "models" / "baseline.joblib"

    trained_baseline.save(path)
    loaded = BaselinePriceModel.load(path)

    assert loaded.estimate(unseen_car()) == trained_baseline.estimate(unseen_car())


def test_load_missing_file_says_which_scripts_to_run(tmp_path: Path) -> None:
    with pytest.raises(PriceModelNotAvailableError, match="train_price_model.py"):
        BaselinePriceModel.load(tmp_path / "missing.joblib")


@pytest.mark.parametrize(
    "make_content",
    [
        pytest.param(lambda model: ["not", "a", "model"], id="wrong-type"),
        pytest.param(lambda model: {"pipeline": None}, id="missing-keys"),
        # Every key of a real artifact, so only the pipeline type check can reject it.
        pytest.param(lambda model: {**vars(model), "pipeline": None}, id="no-pipeline"),
    ],
)
def test_load_rejects_files_that_are_not_a_baseline_model(
    tmp_path: Path,
    trained_baseline: BaselinePriceModel,
    make_content: Callable[[BaselinePriceModel], object],
) -> None:
    path = tmp_path / "broken.joblib"
    joblib.dump(make_content(trained_baseline), path)

    with pytest.raises(PriceModelNotAvailableError, match="train_price_model.py"):
        BaselinePriceModel.load(path)
