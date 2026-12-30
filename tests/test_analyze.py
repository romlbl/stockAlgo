import json

import httpx
from sqlalchemy.orm import Session

from stockbot.agents.analyze import analyze
from stockbot.config import load_config
from stockbot.db.models import Company, Document, Fact, WatchlistEntry
from stockbot.db.session import make_engine
from stockbot.llm.gemini import Gemini


class Source:
    def scores(self, symbol):
        return {}

    def prices(self, symbols):
        return {}


def handler(request):
    system = json.loads(request.content)["systemInstruction"]["parts"][0]["text"]
    answer = {"objections": ["fragile"], "block": True}
    if system.startswith("Tu es analyste"):
        answer = {"thesis": "t", "catalysts": [], "risks": [], "evidence_fact_ids": [1],
                  "horizon_months": 3, "prob_beat_benchmark": 0.6, "invalidation": [], "verdict": "watch"}
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": json.dumps(answer)}]}}]})


def test_analysis_only_when_new_facts(tmp_path):
    engine = make_engine(tmp_path / "t.db")
    with Session(engine) as session, session.begin():
        company = Company(ticker="AAA", name="a")
        session.add(company)
        session.flush()
        session.add(WatchlistEntry(company_id=company.id))
        document = Document(company_id=company.id, source="sec", url="u", content_hash="h", text="x")
        session.add(document)
        session.flush()
        session.add(Fact(document_id=document.id, category="results", statement="s", quote="q"))
    llm = Gemini("k", "m", httpx.MockTransport(handler))
    assert analyze(load_config(), llm, Source(), engine) == 1
    assert analyze(load_config(), llm, Source(), engine) == 0
