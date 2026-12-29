import pandas as pd
import streamlit as st
from sqlalchemy import select

from stockbot.db.models import Company, Document, Task, WatchlistEntry
from stockbot.db.session import make_engine
from stockbot.scheduler import enqueue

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
if st.button("Lancer le crible maintenant"):
    enqueue(engine, "screen")
    st.success("Demande enregistrée, le worker la traite dans les 10 secondes.")
if st.button("Collecter les documents"):
    enqueue(engine, "collect")
    st.success("Demande enregistrée.")
st.button("Actualiser")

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

columns = [Task.created_at.label("créée le (UTC)"), Task.kind.label("tâche"), Task.status.label("état")]
st.header("Dernières tâches")
table(select(*columns).order_by(Task.id.desc()).limit(20))

st.header("Erreurs")
table(select(*columns, Task.error.label("erreur")).where(Task.status == "failed")
      .order_by(Task.id.desc()).limit(10))
