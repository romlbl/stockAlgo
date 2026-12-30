import json
from datetime import date, timedelta

from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session

from stockbot.db.models import Analysis, Company, Position, Signal, WatchlistEntry


def held_ids(session: Session) -> set[int]:
    return set(session.scalars(select(Position.company_id).where(Position.closed_on.is_(None))))


def buy(engine: Engine, ticker: str, day: date, quantity: float, price: float,
        fees: float, stop_price: float) -> None:
    ticker = ticker.strip().upper()
    if not ticker or quantity <= 0 or price <= 0 or not 0 <= stop_price < price:
        raise ValueError("Vérifie le ticker, la quantité, le prix et le seuil (sous le prix d’achat)")
    with Session(engine) as session, session.begin():
        company = session.scalar(select(Company).where(Company.ticker == ticker))
        if company is None:
            company = Company(ticker=ticker, name=ticker)
            session.add(company)
            session.flush()
        analysis = session.scalar(select(Analysis).where(Analysis.company_id == company.id)
                                  .order_by(Analysis.id.desc()).limit(1))
        months = json.loads(analysis.report)["analyst"]["horizon_months"] if analysis else 6
        session.add(Position(company_id=company.id, analysis_id=analysis.id if analysis else None,
                             opened_on=day, due_on=day + timedelta(days=round(min(months, 6) * 30.4)),
                             quantity=quantity, buy_price=price, stop_price=stop_price, fees=fees))
        watched = session.scalar(select(WatchlistEntry.id).where(
            WatchlistEntry.company_id == company.id, WatchlistEntry.removed_at.is_(None)).limit(1))
        if watched is None:  # un titre détenu reste suivi
            session.add(WatchlistEntry(company_id=company.id))
        session.execute(update(Signal).where(Signal.company_id == company.id,
                        Signal.status.in_(["nouveau", "suivi"])).values(status="acheté"))


def sell(engine: Engine, position_id: int, day: date, price: float, fees: float) -> None:
    if price <= 0:
        raise ValueError("Indique le prix de vente")
    with Session(engine) as session, session.begin():
        position = session.get(Position, position_id)
        position.closed_on, position.sell_price = day, price
        position.fees += fees
        position.advice = None


def sell_reasons(position: Position, thesis: dict | None, latest: Analysis | None,
                 today: date) -> list[str]:
    reasons = []
    if position.last_price is not None and position.last_price <= position.stop_price:
        reasons.append("seuil de perte atteint")
    if today >= position.due_on:
        reasons.append("horizon atteint")
    if thesis:
        dates = []
        for catalyst in thesis["catalysts"]:
            try:
                dates.append(date.fromisoformat((catalyst.get("expected_date") or "")[:10]))
            except ValueError:
                pass
        upcoming = [d for d in dates if d >= position.opened_on]
        if upcoming and max(upcoming) < today:
            reasons.append("catalyseur passé")
    if latest and latest.id != position.analysis_id and (latest.blocked or latest.verdict == "avoid"):
        reasons.append("nouvelle analyse défavorable")
    return reasons


def review(session: Session, source, today: date, max_age_days: int) -> None:
    rows = session.execute(select(Position, Company.ticker).join(Company)
                           .where(Position.closed_on.is_(None))).all()
    for position, ticker in rows:
        bars = [b for b in source.prices([ticker]).get(ticker, []) if b["close"]]
        if bars:
            position.last_price = bars[-1]["close"]
            position.price_date = date.fromisoformat(bars[-1]["date"])
        thesis = session.get(Analysis, position.analysis_id) if position.analysis_id else None
        latest = session.scalar(select(Analysis).where(Analysis.company_id == position.company_id)
                                .order_by(Analysis.id.desc()).limit(1))
        reasons = sell_reasons(position, json.loads(thesis.report)["analyst"] if thesis else None,
                               latest, today)
        advice = "Vendre : " + ", ".join(reasons) if reasons else "Conserver"
        if not position.price_date or (today - position.price_date).days > max_age_days:
            advice += " (cours absent ou périmé, vérifie toi-même)"
        position.advice = advice
