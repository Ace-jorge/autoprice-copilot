"""Train the baseline price model, save it and report its validation metrics.

Usage: uv run python scripts/train_price_model.py   (after scripts/download_data.py)
Saves the model to PRICE_MODEL_PATH and the metrics next to it as baseline_metrics.json.

Training builds the concrete adapter on purpose; it does not go through wiring.py,
which is for *using* a price model through its port.
"""

import logging

from autoprice_copilot.config import Settings
from autoprice_copilot.data.kagglex_cohort4 import REVISION, TRAIN_SPLIT, VALIDATION_SPLIT
from autoprice_copilot.data.storage import load_listings, split_path
from autoprice_copilot.pricing.baseline import BaselinePriceModel

METRICS_FILE_NAME = "baseline_metrics.json"

logger = logging.getLogger("train_price_model")


def main() -> None:
    """Train on the train split, evaluate on the validation split and save both outputs."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    settings = Settings()
    train = load_listings(split_path(settings.listings_dir, TRAIN_SPLIT))
    validation = load_listings(split_path(settings.listings_dir, VALIDATION_SPLIT))
    logger.info("Training on %d listings, validating on %d", len(train), len(validation))

    model = BaselinePriceModel.train(train, dataset_revision=REVISION)
    metrics = model.evaluate(train, validation)
    model.save(settings.price_model_path)

    metrics_path = settings.price_model_path.parent / METRICS_FILE_NAME
    metrics_path.write_text(metrics.model_dump_json(indent=2), encoding="utf-8")
    logger.info(
        "Model saved to %s (scikit-learn %s)", settings.price_model_path, model.sklearn_version
    )
    logger.info(
        "Log residual range: [%.4f, %.4f]", model.lower_log_residual, model.upper_log_residual
    )
    logger.info("Validation metrics (%s): %s", model.currency, metrics.model_dump())


if __name__ == "__main__":
    main()
