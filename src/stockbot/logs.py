import logging
from logging.handlers import RotatingFileHandler

from stockbot.config import data_dir


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(),
            RotatingFileHandler(data_dir() / "stockbot.log", maxBytes=1_000_000, backupCount=3),
        ],
        force=True,
    )
