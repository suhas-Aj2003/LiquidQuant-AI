import logging
import sys


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%SZ",
    )
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root = logging.getLogger("liquidquant")
    root.setLevel(level)
    if not root.handlers:
        root.addHandler(handler)
    return root


logger = setup_logging()
