"""Traite à la demande les recherches faites dans l'interface."""
import logging
import os
import time

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from stockbot.agents.analyze import analyze
from stockbot.agents.extract import extract
from stockbot.config import Config, data_dir, load_config
from stockbot.db.models import Analysis, Company
from stockbot.db.session import make_engine
from stockbot.llm.gemini import Gemini
from stockbot.llm.ollama import Ollama
from stockbot.logs import setup_logging
from stockbot.scheduler import run_pending
from stockbot.screening.data import CribleData, refresh
from stockbot.sources.sec import SecClient, collect_company

log = logging.getLogger(__name__)


def research(ticker: str, config: Config, engine: Engine, source, sec, local, remote) -> None:
    info = source.company(ticker, config.market)
    if info is None:
        raise ValueError(f"{ticker} : introuvable parmi les actions américaines de crible")
    with Session(engine) as session:
        company = session.scalar(select(Company).where(Company.ticker == ticker))
        if company is None:
            company = Company(ticker=ticker, name=info["name"] or ticker, sector=info["sector"])
            session.add(company)
        company.cik = company.cik or sec.ciks().get(ticker.replace(".", "-"))
        if not company.cik:
            raise ValueError(f"{ticker} : pas de dépôts SEC")
        session.commit()
        company_id = company.id
        collect_company(sec, session, company)
    extract(config, local, engine, company_id)
    analyze(config, remote, source, engine, company_id)
    with Session(engine) as session:
        if not session.scalar(select(Analysis.id).where(Analysis.company_id == company_id).limit(1)):
            raise RuntimeError(f"{ticker} : pas assez de faits pour une analyse (voir les logs)")


def handle(ticker: str) -> None:
    config, engine = load_config(), make_engine()
    folder = data_dir().parent / "crible"
    refresh(config.crible_data_url, folder)
    research(
        ticker, config, engine, CribleData(folder), SecClient(os.environ["SEC_USER_AGENT"]),
        Ollama(config.ollama_url, config.extract_model),
        Gemini(os.environ["GEMINI_API_KEY"], config.gemini_model, fallbacks=config.gemini_fallbacks),
    )


def main() -> None:
    setup_logging()
    engine = make_engine()
    log.info("En attente de recherches")
    while True:
        run_pending(engine, {"research": handle})
        time.sleep(5)


if __name__ == "__main__":
    main()
