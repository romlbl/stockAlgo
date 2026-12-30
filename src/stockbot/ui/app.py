import json
from datetime import datetime, timedelta, timezone

import pandas as pd
import streamlit as st
from sqlalchemy import select, update

from stockbot.db.models import (
    Analysis, Company, Document, Fact, Prediction, Signal, Task, WatchlistEntry,
)
from stockbot.db.session import make_engine
from stockbot.scheduler import enqueue
from stockbot.ui.positions import render as portfolio

st.set_page_config(page_title="stockbot", layout="wide")
engine = st.cache_resource(make_engine)()


def table(query) -> None:
    with engine.connect() as connection:
        frame = pd.read_sql(query, connection)
    if frame.empty:
        st.info("Rien pour l’instant.")
    else:
        st.dataframe(frame, hide_index=True)


st.title("stockbot")
with engine.connect() as connection:
    last = {}
    for task in connection.execute(select(Task.kind, Task.status, Task.created_at).order_by(Task.id)):
        last[task.kind] = task  # la plus récente de chaque sorte
failed = [kind for kind, task in last.items() if task.status == "failed"]
done = last.get("signals")
limit = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=36)
if failed:
    st.error("Dernier passage en échec : " + ", ".join(failed) + ". Détail dans « Erreurs ».")
if not done or done.status != "done" or done.created_at < limit:
    st.warning("Aucun passage complet depuis plus de 36 heures : les avis affichés peuvent être dépassés.")
if st.button("Lancer le crible maintenant"):
    enqueue(engine, "screen")
    st.success("Demande enregistrée, le worker la traite dans les 10 secondes.")
if st.button("Collecter les documents"):
    enqueue(engine, "collect")
    st.success("Demande enregistrée.")
if st.button("Extraire les faits"):
    enqueue(engine, "extract")
    st.success("Demande enregistrée.")
if st.button("Analyser"):
    enqueue(engine, "analyze")
    st.success("Demande enregistrée.")
st.button("Actualiser")

def set_status(signal_id: int, status: str) -> None:
    with engine.begin() as connection:
        connection.execute(update(Signal).where(Signal.id == signal_id).values(status=status))


portfolio(engine)

st.header("Opportunités")
with engine.connect() as connection:
    found = connection.execute(
        select(Signal.id, Company.ticker, Signal.status, Signal.created_at, Signal.price,
               Analysis.probability, Analysis.report)
        .join(Company, Company.id == Signal.company_id)
        .join(Analysis, Analysis.id == Signal.analysis_id)
        .where(Signal.status.in_(["nouveau", "suivi"]))
        .order_by(Analysis.probability.desc())
    ).all()
if not found:
    st.info("Aucune opportunité pour l’instant.")
for row in found:
    with st.container(border=True):
        st.subheader(f"{row.ticker} · {row.probability:.0%} · {row.status}")
        st.caption(f"Signalé le {row.created_at:%d/%m} à {row.price:.2f} $")
        st.write(json.loads(row.report)["analyst"]["thesis"])
        st.button("Suivre", key=f"f{row.id}", on_click=set_status, args=(row.id, "suivi"))
        st.button("Rejeter", key=f"r{row.id}", on_click=set_status, args=(row.id, "rejeté"))

st.header("Prédictions")
table(
    select(Company.ticker, Prediction.made_on.label("faite le"), Prediction.due_on.label("échéance"),
           Prediction.probability.label("probabilité"), Prediction.stock_return.label("action"),
           Prediction.benchmark_return.label("référence"))
    .join(Analysis, Analysis.id == Prediction.analysis_id)
    .join(Company, Company.id == Analysis.company_id)
    .order_by(Prediction.id.desc())
)

st.header("Analyses")
with engine.connect() as connection:
    analyses = connection.execute(
        select(Company.ticker, Analysis.created_at, Analysis.verdict, Analysis.probability,
               Analysis.blocked, Analysis.report)
        .join(Company, Company.id == Analysis.company_id)
        .order_by(Analysis.id.desc()).limit(20)
    ).all()
for row in analyses:
    report = json.loads(row.report)
    state = "bloquée par la critique" if row.blocked else row.verdict
    with st.expander(f"{row.ticker} · {row.created_at:%d/%m} · {state} · {row.probability:.0%}"):
        analyst, critic = report["analyst"], report["critic"]
        st.write(analyst["thesis"])
        st.write("**Catalyseurs**", analyst["catalysts"])
        st.write("**Risques**", analyst["risks"])
        st.write("**Invalidation**", analyst["invalidation"])
        st.write("**Critique**", critic["objections"])
        st.write("**Faits cités**")
        st.dataframe([f for f in report["facts"] if f["id"] in analyst["evidence_fact_ids"]],
                     hide_index=True)

st.header("Liste de surveillance")
table(
    select(Company.ticker, Company.name.label("nom"), Company.sector.label("secteur"),
           WatchlistEntry.added_at.label("ajouté le (UTC)"))
    .join(WatchlistEntry, WatchlistEntry.company_id == Company.id)
    .where(WatchlistEntry.removed_at.is_(None))
    .order_by(Company.ticker)
)

st.header("Derniers documents")
table(
    select(Company.ticker, Document.source, Document.published_at.label("publié le (UTC)"),
           Document.url.label("lien"))
    .join(Company, Company.id == Document.company_id)
    .order_by(Document.published_at.desc())
    .limit(50)
)

st.header("Faits extraits")
table(
    select(Company.ticker, Fact.category.label("catégorie"), Fact.statement.label("fait"),
           Fact.quote.label("citation"), Document.url.label("lien"))
    .join(Document, Document.id == Fact.document_id)
    .join(Company, Company.id == Document.company_id)
    .order_by(Fact.id.desc())
    .limit(100)
)

columns = [Task.created_at.label("créée le (UTC)"), Task.kind.label("tâche"), Task.status.label("état")]
st.header("Dernières tâches")
table(select(*columns).order_by(Task.id.desc()).limit(20))

st.header("Erreurs")
table(select(*columns, Task.error.label("erreur")).where(Task.status == "failed")
      .order_by(Task.id.desc()).limit(10))
