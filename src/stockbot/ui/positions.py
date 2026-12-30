from datetime import date

import streamlit as st
from sqlalchemy import Engine, select

from stockbot.db.models import Company, Position
from stockbot.portfolio.positions import buy, sell


def render(engine: Engine) -> None:
    st.header("Portefeuille")
    with engine.connect() as connection:
        rows = connection.execute(
            select(Position, Company.ticker).join(Company, Company.id == Position.company_id)
            .order_by(Position.id)).all()
    opened = [r for r in rows if r.closed_on is None]
    for r in opened:
        with st.container(border=True):
            st.subheader(f"{r.ticker} · {r.advice or 'en attente du prochain lancement'}")
            text = (f"{r.quantity:g} actions à {r.buy_price:.2f} $ · seuil {r.stop_price:.2f} $ · "
                    f"échéance {r.due_on:%d/%m/%Y}")
            if r.last_price:
                gain = (r.last_price - r.buy_price) * r.quantity - r.fees
                distance = r.last_price / r.stop_price - 1 if r.stop_price else 0
                text += (f" · cours {r.last_price:.2f} $ au {r.price_date:%d/%m} · "
                         f"résultat {gain:+.2f} $ · marge avant le seuil {distance:.1%}")
            st.write(text)
    if not opened:
        st.info("Aucune position ouverte.")

    with st.expander("Saisir un achat"), st.form("buy"):
        ticker = st.text_input("Ticker")
        day = st.date_input("Date d’achat", value=date.today(), max_value=date.today())
        quantity = st.number_input("Quantité", min_value=0.0, step=1.0)
        price = st.number_input("Prix d’achat ($)", min_value=0.0)
        fees = st.number_input("Frais ($)", min_value=0.0)
        loss = st.number_input("Perte maximale acceptée (%)", min_value=1.0, max_value=90.0, value=10.0)
        if st.form_submit_button("Enregistrer l’achat"):
            try:
                buy(engine, ticker, day, quantity, price, fees, price * (1 - loss / 100))
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))

    if opened:
        with st.expander("Saisir une vente"), st.form("sell"):
            labels = {r.id: f"{r.ticker} ({r.quantity:g}, {r.opened_on:%d/%m})" for r in opened}
            chosen = st.selectbox("Position", list(labels), format_func=labels.get)
            day = st.date_input("Date de vente", value=date.today(), max_value=date.today())
            price = st.number_input("Prix de vente ($)", min_value=0.0)
            fees = st.number_input("Frais de vente ($)", min_value=0.0)
            if st.form_submit_button("Vendre toute la position"):
                try:
                    sell(engine, chosen, day, price, fees)
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

    closed = [{"ticker": r.ticker, "achat": r.opened_on, "vente": r.closed_on,
               "résultat ($)": round((r.sell_price - r.buy_price) * r.quantity - r.fees, 2)}
              for r in rows if r.closed_on]
    if closed:
        st.dataframe(closed, hide_index=True)
