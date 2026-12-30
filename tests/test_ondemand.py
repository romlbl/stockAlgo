import json
from datetime import datetime, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session
from streamlit.testing.v1 import AppTest

from stockbot.config import load_config
from stockbot.db.models import Analysis, Task, WatchlistEntry
from stockbot.db.session import make_engine
from stockbot.llm.gemini import Gemini
from stockbot.llm.ollama import Ollama
from stockbot.ondemand import research
from stockbot.scheduler import enqueue, run_pending

QUOTE = "Revenue increased strongly during the quarter."


class Source:
    def company(self, symbol, market):
        return {"name": "Apple", "sector": "Tech"}

    def scores(self, symbol):
        return {}

    def prices(self, symbols):
        return {}


class Sec:
    def ciks(self):
        return {"AAPL": "0000000001"}

    def filings(self, cik):
        return [{"accessionNumber": "1-2", "form": "10-Q", "primaryDocument": "a.htm",
                 "acceptanceDateTime": datetime.now(timezone.utc).isoformat()}]

    def urls(self, cik, filing):
        return ["http://sec/12/a.htm"]

    def get(self, url):
        return httpx.Response(200, text=QUOTE)


def local(request):
    facts = [{"category": "results", "statement": "Revenue rose", "quote": QUOTE}]
    return httpx.Response(200, json={"message": {"content": json.dumps({"facts": facts})}})


def remote(request):
    answer = {"objections": [], "block": False}
    if b"Tu es analyste" in request.content:
        answer = {"thesis": "t", "catalysts": [], "risks": [], "evidence_fact_ids": [1],
                  "horizon_months": 3, "prob_beat_benchmark": 0.5, "invalidation": [], "verdict": "watch"}
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": json.dumps(answer)}]}}]})


def test_research_then_display(tmp_path, monkeypatch):
    monkeypatch.setenv("STOCKBOT_DATA", str(tmp_path))
    engine = make_engine()

    def handle(ticker):
        research(ticker, load_config(), engine, Source(), Sec(),
                 Ollama("http://o", "m", httpx.MockTransport(local)),
                 Gemini("k", "m", httpx.MockTransport(remote)))

    enqueue(engine, "research:AAPL")
    run_pending(engine, {"screen": lambda: None})  # ignorée par le passage quotidien
    run_pending(engine, {"research": handle})
    with Session(engine) as session:
        assert session.scalar(select(Task.status)) == "done"
        assert session.scalar(select(Analysis.verdict)) == "watch"
        assert session.scalar(select(WatchlistEntry)) is None
    app = AppTest.from_file("../src/stockbot/ui/app.py")
    app.session_state["searched"] = "AAPL"
    app.run(timeout=30)
    assert not app.exception and app.warning
