from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session
from streamlit.testing.v1 import AppTest

from stockbot.db.models import Position, WatchlistEntry
from stockbot.db.session import make_engine
from stockbot.portfolio.positions import buy, review, sell

TODAY = date(2026, 12, 29)


class Source:
    def prices(self, symbols):
        return {s: [{"date": str(TODAY), "close": 85.0}] for s in symbols}


def test_stop_then_sale(tmp_path):
    engine = make_engine(tmp_path / "t.db")
    buy(engine, "aaa", TODAY, 2, 100, 1, 90)
    with Session(engine) as session, session.begin():
        review(session, Source(), TODAY, 7)
    with Session(engine) as session:
        position = session.scalar(select(Position))
        assert position.advice == "Vendre : seuil de perte atteint"
        assert session.scalar(select(WatchlistEntry)) is not None
        position_id = position.id
    sell(engine, position_id, TODAY, 85, 1)
    with Session(engine) as session:
        assert session.get(Position, position_id).fees == 2


def test_purchase_from_interface(tmp_path, monkeypatch):
    monkeypatch.setenv("STOCKBOT_DATA", str(tmp_path))
    app = AppTest.from_file("../src/stockbot/ui/app.py").run(timeout=30)
    next(t for t in app.text_input if t.label == "Ticker").set_value("AAA")
    app.number_input[0].set_value(2.0)
    app.number_input[1].set_value(100.0)
    next(b for b in app.button if b.label == "Enregistrer l’achat").click().run(timeout=30)
    assert not app.exception and not app.error
    with Session(make_engine(tmp_path / "stockbot.db")) as session:
        assert session.scalar(select(Position.stop_price)) == 90
