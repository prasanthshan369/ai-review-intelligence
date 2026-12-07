import logging


def configure_logging(level: str = "INFO") -> None:
    """Configure root logging level and format without crashing on unknown strings."""
    normalized = level.strip().upper()
    numeric_level = logging.getLevelNamesMapping().get(normalized, logging.INFO)

    logging.basicConfig(
        level=numeric_level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    # Apply level even when handlers already exist (e.g. pytest caplog or uvicorn).
    logging.getLogger().setLevel(numeric_level)
