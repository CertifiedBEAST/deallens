"""Logging setup. Use logging, not print: it has levels, timestamps and module
names, and in Phase 5 the same calls flow into Application Insights."""

import logging


def setup_logging(level: int = logging.INFO) -> None:
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    # The HTTP libraries log every request at INFO; that's noise for us.
    for noisy in ("httpx", "httpx2"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
