import logging

from stockbot.config import load_config
from stockbot.db.session import make_engine
from stockbot.logs import setup_logging


def main() -> None:
    setup_logging()
    config = load_config()
    engine = make_engine()
    logging.getLogger(__name__).info("Base prête : %s (marché %s)", engine.url, config.market)


if __name__ == "__main__":
    main()
