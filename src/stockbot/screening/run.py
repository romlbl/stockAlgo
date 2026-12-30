import json
import logging
from datetime import date

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from stockbot.config import Config, data_dir, load_config
from stockbot.db.models import Company, ScreenRun, WatchlistEntry, now
from stockbot.db.session import make_engine
from stockbot.logs import setup_logging
from stockbot.portfolio.positions import held_ids
from stockbot.screening.data import CribleData, refresh
from stockbot.screening.filters import is_liquid

log = logging.getLogger(__name__)


def run_screen(config: Config, source: CribleData, engine: Engine, today: date) -> list[str]:
    query = config.screen_filter
    rows = source.screen(config.market, query)
    bars = source.prices([row["symbol"] for row in rows])
    kept = [
        row for row in rows
        if is_liquid(bars.get(row["symbol"], []), config.min_dollar_volume,
                     config.max_price_age_days, today)
    ][: config.watchlist_max]
    if not kept:  # données absentes ou périmées : on ne vide pas la liste
        log.warning("Aucun titre retenu, liste de surveillance inchangée")
        return []

    with Session(engine) as session, session.begin():
        active = {
            ticker: entry
            for ticker, entry in session.execute(
                select(Company.ticker, WatchlistEntry)
                .join(Company, Company.id == WatchlistEntry.company_id)
                .where(WatchlistEntry.removed_at.is_(None))
            )
        }
        for row in kept:
            symbol = row["symbol"]
            if active.pop(symbol, None):
                continue
            company = session.scalar(select(Company).where(Company.ticker == symbol))
            if company is None:
                company = Company(ticker=symbol, name=row.get("name") or symbol, sector=row.get("sector"))
                session.add(company)
                session.flush()
            session.add(WatchlistEntry(company_id=company.id))
        held = held_ids(session)
        for entry in active.values():
            if entry.company_id not in held:  # un titre détenu reste suivi
                entry.removed_at = now()
        tickers = [row["symbol"] for row in kept]
        session.add(ScreenRun(query=query, tickers=json.dumps(tickers)))
    return tickers


def main() -> None:
    setup_logging()
    config = load_config()
    folder = data_dir().parent / "crible"
    refresh(config.crible_data_url, folder)
    tickers = run_screen(config, CribleData(folder), make_engine(), date.today())
    log.info("%d titres retenus : %s", len(tickers), ", ".join(tickers))


if __name__ == "__main__":
    main()
