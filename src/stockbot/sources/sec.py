"""Collecte des dépôts SEC (10-K, 10-Q, 8-K et communiqués joints) des titres suivis."""
import hashlib
import logging
import os
import re
import time
from datetime import datetime, timedelta
from html.parser import HTMLParser

import httpx
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from stockbot.db.models import Company, Document, WatchlistEntry, now
from stockbot.db.session import make_engine

log = logging.getLogger(__name__)
FORMS = {"10-K", "10-Q", "8-K"}
LOOKBACK_DAYS = 120
ARCHIVES = "https://www.sec.gov/Archives/edgar/data"


class _Text(HTMLParser):
    SKIP = {"script", "style", "ix:header"}  # ix:header : données XBRL cachées

    def __init__(self):
        super().__init__()
        self.parts, self.skipped = [], 0

    def handle_starttag(self, tag, attrs):
        self.skipped += tag in self.SKIP
        if tag in {"p", "div", "tr", "br", "li"}:
            self.parts.append("\n")
        elif tag == "td":
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self.skipped -= 1

    def handle_data(self, data):
        if not self.skipped:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    parser = _Text()
    parser.feed(html)
    text = re.sub(r"[^\S\n]+", " ", "".join(parser.parts))
    return re.sub(r"\s*\n\s*", "\n", text).strip()


class SecClient:
    def __init__(self, user_agent: str, transport: httpx.BaseTransport | None = None, pause: float = 0.2):
        self.http = httpx.Client(headers={"User-Agent": user_agent}, timeout=60,
                                 follow_redirects=True, transport=transport)
        self.pause = pause  # reste bien sous la limite de 10 requêtes par seconde

    def get(self, url: str) -> httpx.Response:
        time.sleep(self.pause)
        response = self.http.get(url)
        response.raise_for_status()
        return response

    def ciks(self) -> dict[str, str]:
        data = self.get("https://www.sec.gov/files/company_tickers.json").json()
        return {row["ticker"]: str(row["cik_str"]).zfill(10) for row in data.values()}

    def filings(self, cik: str) -> list[dict]:
        recent = self.get(f"https://data.sec.gov/submissions/CIK{cik}.json").json()["filings"]["recent"]
        keys = ("accessionNumber", "form", "primaryDocument", "acceptanceDateTime")
        return [dict(zip(keys, values)) for values in zip(*(recent[k] for k in keys))]

    def urls(self, cik: str, filing: dict) -> list[str]:
        folder = f"{ARCHIVES}/{int(cik)}/{filing['accessionNumber'].replace('-', '')}"
        urls = [f"{folder}/{filing['primaryDocument']}"]
        if filing["form"] == "8-K":  # le communiqué est souvent en pièce jointe (EX-99)
            items = self.get(f"{folder}/index.json").json()["directory"]["item"]
            urls += [f"{folder}/{i['name']}" for i in items
                     if re.search(r"ex[\w-]*99.*\.html?$", i["name"], re.IGNORECASE)]
        return list(dict.fromkeys(urls))


def collect_company(client: SecClient, session: Session, company: Company) -> int:
    cutoff = now() - timedelta(days=LOOKBACK_DAYS)
    added = 0
    for filing in client.filings(company.cik):
        published = datetime.fromisoformat(filing["acceptanceDateTime"].replace("Z", "+00:00"))
        if filing["form"] not in FORMS or published < cutoff or not filing["primaryDocument"]:
            continue
        folder = f"/{filing['accessionNumber'].replace('-', '')}/"
        # un dépôt est enregistré en entier ou pas du tout
        if session.scalar(select(Document.id).where(Document.url.contains(folder)).limit(1)):
            continue
        for url in client.urls(company.cik, filing):
            text = html_to_text(client.get(url).text)
            session.add(Document(
                company_id=company.id, source=f"sec {filing['form']}", url=url,
                content_hash=hashlib.sha256(text.encode()).hexdigest(),
                published_at=published, text=text,
            ))
            added += 1
        session.commit()
    return added


def collect(client: SecClient, engine: Engine) -> int:
    ciks = client.ciks()
    added, errors = 0, []
    with Session(engine) as session:
        companies = session.scalars(
            select(Company).join(WatchlistEntry, WatchlistEntry.company_id == Company.id)
            .where(WatchlistEntry.removed_at.is_(None))
        ).all()
        for company in companies:
            ticker = company.ticker
            company.cik = company.cik or ciks.get(ticker.replace(".", "-"))
            if not company.cik:
                log.warning("%s : pas de CIK, ignoré", ticker)
                continue
            try:
                added += collect_company(client, session, company)
            except (httpx.HTTPError, KeyError, ValueError) as exc:
                session.rollback()
                errors.append(f"{ticker} ({type(exc).__name__})")
        session.commit()
    log.info("SEC : %d nouveaux documents", added)
    if errors:
        raise RuntimeError("Collecte incomplète : " + ", ".join(errors))
    return added


def main() -> None:
    user_agent = os.getenv("SEC_USER_AGENT", "")
    if "@" not in user_agent:
        raise RuntimeError("Ajoute SEC_USER_AGENT=stockbot ton.email@exemple.fr dans .env")
    collect(SecClient(user_agent), make_engine())
