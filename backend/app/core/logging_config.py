
import logging
import sys
import time


def setup_logging():
    formatter = logging.Formatter(
        fmt=(
            "%(asctime)s.%(msecs)03dZ | "
            "%(levelname)-8s | "
            "%(name)s | "
            "%(filename)s:%(lineno)d in %(funcName)s | "
            "%(message)s"
        ),
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    formatter.converter = time.gmtime

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    logging.basicConfig(
        level=logging.INFO,
        handlers=[handler],
        force=True,
    )


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
