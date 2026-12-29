import json

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from stockbot.agents.extract import chunks, extract
from stockbot.config import load_config
from stockbot.db.models import Company, Document, Fact, WatchlistEntry
from stockbot.db.session import make_engine
from stockbot.llm.ollama import Ollama

TEXT = "Revenue increased 12% to $340 million in the third quarter."


def handler(request):
    if request.url.path == "/api/show":
        return httpx.Response(200, json={})
    good = {"category": "results", "statement": "Revenue rose 12%", "quote": TEXT}
    invented = {**good, "quote": "The company signed a huge new contract."}
    wrong_number = {**good, "statement": "Revenue rose 21%"}
    content = json.dumps({"facts": [good, invented, wrong_number]})
    return httpx.Response(200, json={"message": {"content": content}})


def test_only_supported_facts_are_kept(tmp_path):
    engine = make_engine(tmp_path / "t.db")
    with Session(engine) as session, session.begin():
        company = Company(ticker="AAA", name="a")
        session.add(company)
        session.flush()
        session.add(WatchlistEntry(company_id=company.id))
        session.add(Document(company_id=company.id, source="sec", url="u", content_hash="h", text=TEXT))
    llm = Ollama("http://test", "m", httpx.MockTransport(handler))
    assert extract(load_config(), llm, engine) == 1
    assert extract(load_config(), llm, engine) == 0  # pas de relecture
    with Session(engine) as session:
        assert session.scalar(select(Fact.statement)) == "Revenue rose 12%"


def test_chunks_are_bounded():
    parts = chunks("a" * 30_000 + "\nguidance", 2)
    assert len(parts) == 2 and all(len(p) <= 12_000 for p in parts) and "guidance" in parts[-1]
