"""Passage quotidien : exécute les tâches puis s'arrête."""
from stockbot.db.session import make_engine
from stockbot.logs import setup_logging
from stockbot.scheduler import enqueue, recover, run_pending


def main() -> None:
    setup_logging()
    engine = make_engine()
    recover(engine)
    for kind in ("screen", "collect", "extract"):
        enqueue(engine, kind)
    run_pending(engine)


if __name__ == "__main__":
    main()
