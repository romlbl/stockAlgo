import json
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import streamlit as st
from sqlalchemy import select, update

from stockbot.config import data_dir
from stockbot.db.models import (
    Analysis, Company, Document, Fact, Position, Prediction, Signal, Task, WatchlistEntry,
)
from stockbot.db.session import make_engine
from stockbot.scheduler import enqueue
from stockbot.screening.data import CribleData
from stockbot.signals.run import has_catalyst
from stockbot.signals.timing import timing_problems
from stockbot.ui.positions import render as portfolio

VERDICTS = {"buy_candidate": "Achat possible", "watch": "À surveiller", "avoid": "À éviter"}

st.set_page_config(page_title="stockbot", layout="wide")
engine = st.cache_resource(make_engine)()


def rows(query) -> list:
    with engine.connect() as connection:
        return connection.execute(query).all()


def table(query, empty: str, **options) -> None:
    found = rows(query)
    if found:
        st.dataframe(pd.DataFrame([r._asdict() for r in found]), hide_index=True, **options)
    else:
        st.info(empty)


def clean(text: str) -> str:
    return text.replace("$", "\\$")  # sinon Streamlit lit les montants comme des formules


def set_status(signal_id: int, status: str) -> None:
    with engine.begin() as connection:
        connection.execute(update(Signal).where(Signal.id == signal_id).values(status=status))


watched = rows(
    select(Company.id, Company.ticker, Company.name, Company.sector)
    .join(WatchlistEntry, WatchlistEntry.company_id == Company.id)
    .where(WatchlistEntry.removed_at.is_(None)).order_by(Company.ticker))
latest = {a.company_id: a for a in rows(
    select(Analysis.company_id, Analysis.verdict, Analysis.probability, Analysis.blocked,
           Analysis.created_at, Analysis.report, Analysis.model).order_by(Analysis.id))}
signals = rows(
    select(Signal.id, Signal.status, Signal.price, Signal.created_at, Company.ticker,
           Analysis.probability, Analysis.report)
    .join(Company, Company.id == Signal.company_id)
    .join(Analysis, Analysis.id == Signal.analysis_id)
    .where(Signal.status.in_(["nouveau", "suivi"])).order_by(Analysis.probability.desc()))
positions = rows(select(Position.advice).where(Position.closed_on.is_(None)))
to_sell = sum((p.advice or "").startswith("Vendre") for p in positions)

st.title("stockbot")
tasks = {t.kind: t for t in rows(select(Task.kind, Task.status, Task.created_at).order_by(Task.id))}
failed = [kind for kind, task in tasks.items() if task.status == "failed"]
done = tasks.get("signals")
limit = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=36)
if failed:
    st.error("Dernier passage en échec : " + ", ".join(failed) + ". Détail dans l’onglet Activité.")
if not done or done.status != "done" or done.created_at < limit:
    st.warning("Aucun passage complet depuis plus de 36 heures : les avis peuvent être dépassés.")
else:
    st.caption(f"Dernier passage complet le {done.created_at:%d/%m à %H:%M} UTC")
if to_sell:
    st.error(f"{to_sell} position(s) à vendre : voir l’onglet Portefeuille.")

overview, chances, firms, search, wallet, performance, activity = st.tabs(
    ["Vue d’ensemble", f"Opportunités ({len(signals)})", "Entreprises", "Rechercher",
     "Portefeuille",
     "Performance", "Activité"])

def show_company(company) -> None:
    ticker = company.ticker
    try:
        bars = CribleData(data_dir().parent / "crible").prices([ticker]).get(ticker, [])
    except Exception:  # données crible absentes : la fiche reste utilisable
        bars = []
    if bars:
        st.line_chart(pd.DataFrame(bars[-250:]).set_index("date")["close"])
    analysis = latest.get(company.id)
    if not analysis:
        st.info("Pas encore d’analyse pour ce titre.")
    else:
        report = json.loads(analysis.report)
        analyst = report["analyst"]
        state = "Bloqué par la critique" if analysis.blocked else VERDICTS.get(analysis.verdict)
        st.subheader(f"{state}, {analysis.probability:.0%}")
        st.caption(f"Analyse du {analysis.created_at:%d/%m/%Y}, {analysis.model}")
        st.write(clean(analyst["thesis"]))
        positive, negative = st.columns(2)
        positive.markdown("**Catalyseurs**")
        for c in analyst["catalysts"]:
            positive.markdown(clean(f"- {c['event']} ({c.get('expected_date') or 'sans date'})"))
        negative.markdown("**Risques et objections**")
        for text in analyst["risks"] + report["critic"]["objections"]:
            negative.markdown(clean(f"- {text}"))
    with st.expander("Faits et sources"):
        table(select(Fact.category.label("catégorie"), Fact.statement.label("fait"),
                     Fact.quote.label("citation"), Document.url.label("source"))
              .join(Document).where(Document.company_id == company.id)
              .order_by(Document.published_at.desc()).limit(100),
              "Aucun fait extrait.",
              column_config={"source": st.column_config.LinkColumn(display_text="ouvrir")})
    if analysis:
        problems = []
        if analysis.verdict != "buy_candidate":
            problems.append("avis non favorable")
        if analysis.blocked:
            problems.append("bloqué par la critique")
        if not has_catalyst(report, date.today()):
            problems.append("pas de catalyseur daté dans les 6 mois")
        problems += timing_problems(bars)
        if problems:
            st.warning("Critères de signal non remplis : " + ", ".join(problems))
        else:
            st.success("Tous les critères de signal sont remplis.")


with overview:
    analysed = [latest[c.id] for c in watched if c.id in latest]
    buyable = [a for a in analysed if a.verdict == "buy_candidate" and not a.blocked]
    for column, label, value in zip(
            st.columns(5),
            ["Titres suivis", "Analysés", "Achat possible", "Opportunités", "Positions ouvertes"],
            [len(watched), len(analysed), len(buyable), len(signals), len(positions)]):
        column.metric(label, value, border=True)
    if watched:
        summary = []
        for c in watched:
            a = latest.get(c.id)
            summary.append({
                "Ticker": c.ticker, "Entreprise": c.name, "Secteur": c.sector,
                "Avis": "Pas encore analysé" if not a else
                        "Bloqué par la critique" if a.blocked else VERDICTS.get(a.verdict, a.verdict),
                "Probabilité": a.probability * 100 if a else None,
            })
        st.dataframe(summary, hide_index=True, column_config={
            "Probabilité": st.column_config.ProgressColumn(
                format="%d %%", min_value=0, max_value=100,
                help="Estimation de l’IA de battre l’action américaine médiane")})
    else:
        st.info("Aucun titre suivi. Lance sh lancer.sh.")

with chances:
    if not signals:
        st.info("Aucune opportunité : il faut un avis favorable non bloqué, un catalyseur daté "
                "et un cours bien orienté.")
    for s in signals:
        with st.container(border=True):
            head, keep, drop = st.columns([6, 1, 1])
            head.subheader(s.ticker)
            head.caption(f"{s.probability:.0%}, {s.status}, signalé le {s.created_at:%d/%m} "
                         f"à {s.price:.2f} USD")
            keep.button("Suivre", key=f"f{s.id}", on_click=set_status, args=(s.id, "suivi"))
            drop.button("Rejeter", key=f"r{s.id}", on_click=set_status, args=(s.id, "rejeté"))
            st.write(clean(json.loads(s.report)["analyst"]["thesis"]))

with firms:
    if not watched:
        st.info("Aucun titre suivi.")
    else:
        by_ticker = {c.ticker: c for c in watched}
        show_company(by_ticker[st.selectbox("Entreprise", list(by_ticker))])

with search:
    with st.form("search"):
        wanted = st.text_input("Ticker d’une action américaine", placeholder="AAPL").strip().upper()
        asked = st.form_submit_button("Analyser ce titre")
    if asked and wanted:
        enqueue(engine, f"research:{wanted[:12]}")
        st.session_state["searched"] = wanted[:12]
    searched = st.session_state.get("searched")
    if searched:
        task = rows(select(Task.status, Task.error).where(Task.kind == f"research:{searched}")
                    .order_by(Task.id.desc()).limit(1))[0]
        if task.status in ("pending", "running"):
            st.info(f"{searched} : analyse en cours, compte quelques minutes.")
            st.button("Actualiser")
        elif task.status == "failed":
            st.error(task.error)
        else:
            found = rows(select(Company.id, Company.ticker).where(Company.ticker == searched))
            show_company(found[0])

with wallet:
    portfolio(engine)

with performance:
    table(select(Company.ticker, Prediction.made_on.label("faite le"),
                 Prediction.due_on.label("échéance"), Prediction.probability.label("probabilité"),
                 Prediction.stock_return.label("action"),
                 Prediction.benchmark_return.label("référence"))
          .join(Analysis, Analysis.id == Prediction.analysis_id)
          .join(Company, Company.id == Analysis.company_id).order_by(Prediction.id.desc()),
          "Les prédictions apparaîtront après la première analyse.")

with activity:
    st.caption("Sans worker actif, une demande est traitée au prochain sh lancer.sh.")
    for column, (label, kind) in zip(st.columns(5), [
            ("Lancer le crible", "screen"), ("Collecter", "collect"), ("Extraire", "extract"),
            ("Analyser", "analyze"), ("Calculer les signaux", "signals")]):
        if column.button(label):
            enqueue(engine, kind)
            column.success("Demande enregistrée.")
    table(select(Task.created_at.label("créée le (UTC)"), Task.kind.label("tâche"),
                 Task.status.label("état"), Task.error.label("erreur"))
          .order_by(Task.id.desc()).limit(30), "Aucune tâche.")
