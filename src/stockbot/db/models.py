from datetime import date, datetime, timezone

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now() -> datetime:
    return datetime.now(timezone.utc)  # tout est daté en UTC


class Base(DeclarativeBase):
    pass


class Company(Base):
    __tablename__ = "companies"
    id: Mapped[int] = mapped_column(primary_key=True)
    ticker: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    cik: Mapped[str | None] = mapped_column(String(10))
    sector: Mapped[str | None] = mapped_column(String(100))
    investor_url: Mapped[str | None] = mapped_column(Text)


class WatchlistEntry(Base):
    __tablename__ = "watchlist"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    added_at: Mapped[datetime] = mapped_column(default=now)
    removed_at: Mapped[datetime | None]


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"))
    source: Mapped[str] = mapped_column(String(30))
    url: Mapped[str] = mapped_column(Text, unique=True)
    content_hash: Mapped[str] = mapped_column(String(64), index=True)
    published_at: Mapped[datetime | None]
    fetched_at: Mapped[datetime] = mapped_column(default=now)
    text: Mapped[str] = mapped_column(Text)


class Task(Base):
    __tablename__ = "tasks"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(10), default="pending", index=True)
    created_at: Mapped[datetime] = mapped_column(default=now)
    error: Mapped[str | None] = mapped_column(Text)


class ScreenRun(Base):
    __tablename__ = "screen_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_at: Mapped[datetime] = mapped_column(default=now)
    query: Mapped[str] = mapped_column(Text)
    tickers: Mapped[str] = mapped_column(Text)  # liste JSON


class Fact(Base):
    __tablename__ = "facts"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    category: Mapped[str] = mapped_column(String(20))
    statement: Mapped[str] = mapped_column(Text)
    quote: Mapped[str] = mapped_column(Text)


class Extraction(Base):
    """Un passage de l'extracteur sur un document, pour ne pas le relire."""
    __tablename__ = "extractions"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), unique=True)
    model: Mapped[str] = mapped_column(String(60))
    done_at: Mapped[datetime] = mapped_column(default=now)
    accepted: Mapped[int]
    rejected: Mapped[int]
    failed_chunks: Mapped[int]
    seconds: Mapped[float]


class Analysis(Base):
    """Jamais réécrite : chaque nouvelle analyse ajoute une ligne."""
    __tablename__ = "analyses"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(default=now)
    model: Mapped[str] = mapped_column(String(60))
    prompt_version: Mapped[str] = mapped_column(String(10))
    last_fact_id: Mapped[int]
    verdict: Mapped[str] = mapped_column(String(15))
    probability: Mapped[float]
    blocked: Mapped[bool]
    report: Mapped[str] = mapped_column(Text)  # JSON : analyste, critique, données fournies


class Prediction(Base):
    """Écrite une fois ; seul le résultat réel est complété à l'échéance."""
    __tablename__ = "predictions"
    id: Mapped[int] = mapped_column(primary_key=True)
    analysis_id: Mapped[int] = mapped_column(ForeignKey("analyses.id"), unique=True)
    made_on: Mapped[date]
    due_on: Mapped[date]
    probability: Mapped[float]
    start_price: Mapped[float]
    stock_return: Mapped[float | None]
    benchmark_return: Mapped[float | None]


class Signal(Base):
    __tablename__ = "signals"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    analysis_id: Mapped[int] = mapped_column(ForeignKey("analyses.id"), unique=True)
    created_at: Mapped[datetime] = mapped_column(default=now)
    status: Mapped[str] = mapped_column(String(10), default="nouveau")
    price: Mapped[float]


class Position(Base):
    __tablename__ = "positions"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    analysis_id: Mapped[int | None] = mapped_column(ForeignKey("analyses.id"))  # thèse à l'achat
    opened_on: Mapped[date]
    due_on: Mapped[date]
    quantity: Mapped[float]
    buy_price: Mapped[float]
    stop_price: Mapped[float]
    fees: Mapped[float] = mapped_column(default=0)  # achat puis vente cumulés
    closed_on: Mapped[date | None]
    sell_price: Mapped[float | None]
    last_price: Mapped[float | None]
    price_date: Mapped[date | None]
    advice: Mapped[str | None] = mapped_column(Text)
