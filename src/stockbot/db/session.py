from pathlib import Path

from sqlalchemy import Engine, create_engine, event

from stockbot.config import data_dir
from stockbot.db.models import Base


def make_engine(path: Path | None = None) -> Engine:
    engine = create_engine(f"sqlite:///{path or data_dir() / 'stockbot.db'}")

    @event.listens_for(engine, "connect")
    def set_pragmas(conn, _record):
        cursor = conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")  # lecture pendant l'écriture
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    return engine
