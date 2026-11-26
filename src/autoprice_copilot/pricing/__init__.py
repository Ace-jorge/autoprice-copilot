"""Price models behind the ``PriceModel`` port (see ``pricing.base``).

Nothing is re-exported here on purpose: importing the port must not load
scikit-learn, so callers import ``pricing.base`` and never the adapters.
"""
