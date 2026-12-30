import json
import logging
from datetime import date, timedelta

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from stockbot.config import Config, data_dir, load_config
from stockbot.db.models import Analysis, Company, Prediction, Signal, WatchlistEntry
from stockbot.db.session import make_engine
from stockbot.portfolio.positions import held_ids, review
from stockbot.screening.data import CribleData
from stockbot.signals.timing import timing_problems

log = logging.getLogger(__name__)


def close_on(bars: list[dict], day: date) -> float | None:
    return next((b["close"] for b in reversed(bars) if b["close"] and b["date"] <= str(day)), None)


def has_catalyst(report: dict, today: date) -> bool:
    for catalyst in report["analyst"]["catalysts"]:
        try:
            expected = date.fromisoformat((catalyst.get("expected_date") or "")[:10])
        except ValueError:
            continue
        if today <= expected <= today + timedelta(days=183):
            return True
    return False


def record_predictions(session: Session, source: CribleData) -> None:
    known = select(Prediction.analysis_id)
    rows = session.execute(select(Analysis, Company.ticker).join(Company)
                           .where(Analysis.id.not_in(known))).all()
    for analysis, ticker in rows:
        made_on = analysis.created_at.date()
        price = close_on(source.prices([ticker]).get(ticker, []), made_on)
        if price is None:
            continue
        months = json.loads(analysis.report)["analyst"]["horizon_months"]
        session.add(Prediction(analysis_id=analysis.id, made_on=made_on, probability=analysis.probability,
                               due_on=made_on + timedelta(days=round(months * 30.4)), start_price=price))


def resolve_predictions(session: Session, source: CribleData, market: str) -> None:
    rows = session.execute(
        select(Prediction, Company.ticker)
        .join(Analysis, Analysis.id == Prediction.analysis_id)
        .join(Company, Company.id == Analysis.company_id)
        .where(Prediction.stock_return.is_(None))).all()
    for prediction, ticker in rows:
        bars = source.prices([ticker]).get(ticker, [])
        if not bars or bars[-1]["date"] < str(prediction.due_on):
            continue  # échéance pas encore atteinte
        start, end = close_on(bars, prediction.made_on), close_on(bars, prediction.due_on)
        if start and end:
            prediction.stock_return = end / start - 1
            prediction.benchmark_return = source.median_return(market, prediction.made_on, prediction.due_on)


def signals(config: Config, source: CribleData, engine: Engine, today: date) -> int:
    created = 0
    with Session(engine) as session, session.begin():
        record_predictions(session, source)
        resolve_predictions(session, source, config.market)
        latest = select(func.max(Analysis.id)).group_by(Analysis.company_id)
        watched = select(WatchlistEntry.company_id).where(WatchlistEntry.removed_at.is_(None))
        rows = session.execute(
            select(Analysis, Company.ticker).join(Company)
            .where(Analysis.id.in_(latest), Analysis.company_id.in_(watched))).all()
        held = held_ids(session)
        review(session, source, today, config.max_price_age_days)
        for analysis, ticker in rows:
            if analysis.company_id in held:
                continue  # déjà détenu : voir le portefeuille
            active = session.scalars(select(Signal).where(
                Signal.company_id == analysis.company_id, Signal.status.in_(["nouveau", "suivi"]))).all()
            bars = source.prices([ticker]).get(ticker, [])
            problems = []
            if analysis.verdict != "buy_candidate":
                problems.append(f"verdict {analysis.verdict}")
            if analysis.blocked:
                problems.append("bloquée par la critique")
            if not has_catalyst(json.loads(analysis.report), today):
                problems.append("pas de catalyseur daté dans les 6 mois")
            if problems:  # la nouvelle analyse ne soutient plus l'achat
                for signal in active:
                    signal.status = "périmé"
            if not bars or (today - date.fromisoformat(bars[-1]["date"])).days > config.max_price_age_days:
                problems.append("cours périmés")
            else:
                problems += timing_problems(bars)
            if problems:
                log.info("%s : pas de signal (%s)", ticker, ", ".join(problems))
            elif not active and not session.scalar(
                    select(Signal.id).where(Signal.analysis_id == analysis.id)):
                session.add(Signal(company_id=analysis.company_id, analysis_id=analysis.id,
                                   price=bars[-1]["close"]))
                created += 1
    log.info("%d nouveaux signaux", created)
    return created


def main() -> None:
    config = load_config()
    signals(config, CribleData(data_dir().parent / "crible"), make_engine(), date.today())
