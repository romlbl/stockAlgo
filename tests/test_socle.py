import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from stockbot.config import load_config
from stockbot.db.models import Company
from stockbot.db.session import make_engine


def test_config():
    assert load_config().watchlist_max > 0


def test_tables(tmp_path):
    engine = make_engine(tmp_path / "test.db")
    tables = set(inspect(engine).get_table_names())
    assert {"companies", "watchlist", "documents", "tasks"} <= tables


def test_ticker_unique(tmp_path):
    with Session(make_engine(tmp_path / "test.db")) as session:
        session.add_all([Company(ticker="AAA", name="a"), Company(ticker="AAA", name="b")])
        with pytest.raises(IntegrityError):
            session.commit()
