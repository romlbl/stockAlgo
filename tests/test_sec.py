import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from stockbot.db.models import Company, Document, WatchlistEntry, now
from stockbot.db.session import make_engine
from stockbot.sources.sec import SecClient, collect, html_to_text


def handler(request):
    url = str(request.url)
    if url.endswith("company_tickers.json"):
        return httpx.Response(200, json={"0": {"ticker": "AAA", "cik_str": 123}})
    if url.endswith("CIK0000000123.json"):
        recent = {"accessionNumber": ["0001-26-000001"], "form": ["8-K"],
                  "primaryDocument": ["main.htm"], "acceptanceDateTime": [now().isoformat()]}
        return httpx.Response(200, json={"filings": {"recent": recent}})
    if url.endswith("index.json"):
        return httpx.Response(200, json={"directory": {"item": [{"name": "ex99-1.htm"}, {"name": "a.jpg"}]}})
    return httpx.Response(200, text=f"<p>Document {request.url.path}</p>")


def test_collect_without_duplicates(tmp_path):
    engine = make_engine(tmp_path / "t.db")
    with Session(engine) as session, session.begin():
        company = Company(ticker="AAA", name="a")
        session.add(company)
        session.flush()
        session.add(WatchlistEntry(company_id=company.id))
    client = SecClient("test a@b.c", httpx.MockTransport(handler), pause=0)
    assert collect(client, engine) == 2
    assert collect(client, engine) == 0
    with Session(engine) as session:
        assert len(session.scalars(select(Document)).all()) == 2


def test_html_to_text():
    assert html_to_text("<style>x</style><p>Ventes :   12</p><div>fin</div>") == "Ventes : 12\nfin"
