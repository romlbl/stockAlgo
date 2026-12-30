import json
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from stockbot.config import load_config
from stockbot.db.models import Analysis, Company, Prediction, Signal, WatchlistEntry
from stockbot.db.session import make_engine
from stockbot.signals.run import signals
from stockbot.signals.timing import timing_problems

TODAY = date(2026, 12, 29)


def bars(end=TODAY):
    # hausse régulière avec des replis, sans surchauffe
    return [{"date": str(end - timedelta(days=249 - i)), "volume": 1000.0,
             "close": 100 + i * 0.1 + (0.5 if i % 2 else -0.5)} for i in range(250)]


class Source:
    end = TODAY

    def prices(self, symbols):
        return {s: bars(self.end) for s in symbols}

    def median_return(self, market, start, end):
        return 0.01


def test_signal_then_prediction_resolved(tmp_path):
    assert timing_problems(bars()) == []
    engine = make_engine(tmp_path / "t.db")
    report = {"analyst": {"horizon_months": 1, "thesis": "t",
                          "catalysts": [{"event": "résultats", "expected_date": "2027-02-01"}]}}
    with Session(engine) as session, session.begin():
        company = Company(ticker="AAA", name="a")
        session.add(company)
        session.flush()
        session.add(WatchlistEntry(company_id=company.id))
        session.add(Analysis(company_id=company.id, model="m", prompt_version="v1", last_fact_id=1,
                             verdict="buy_candidate", probability=0.6, blocked=False,
                             created_at=datetime(2026, 12, 29), report=json.dumps(report)))
    source = Source()
    assert signals(load_config(), source, engine, TODAY) == 1
    assert signals(load_config(), source, engine, TODAY) == 0
    source.end = date(2027, 2, 15)
    signals(load_config(), source, engine, source.end)
    with Session(engine) as session:
        assert session.scalar(select(Prediction.benchmark_return)) == 0.01
        assert session.scalar(select(Signal.status)) == "périmé"  # catalyseur passé
