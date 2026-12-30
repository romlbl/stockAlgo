from sqlalchemy import select
from sqlalchemy.orm import Session
from streamlit.testing.v1 import AppTest

from stockbot.db.models import Task
from stockbot.db.session import make_engine
from stockbot.scheduler import enqueue, run_pending


def test_tasks_succeed_and_fail(tmp_path):
    engine = make_engine(tmp_path / "t.db")

    def boom():
        raise ValueError("réseau coupé")

    enqueue(engine, "ok")
    enqueue(engine, "ok")  # pas de doublon
    enqueue(engine, "ko")
    run_pending(engine, {"ok": lambda: None, "ko": boom})
    with Session(engine) as session:
        tasks = session.scalars(select(Task).order_by(Task.id)).all()
        assert [t.status for t in tasks] == ["done", "failed"]
        assert "réseau coupé" in tasks[1].error


def test_interface_loads(tmp_path, monkeypatch):
    monkeypatch.setenv("STOCKBOT_DATA", str(tmp_path))
    app = AppTest.from_file("../src/stockbot/ui/app.py").run(timeout=30)
    assert not app.exception
    next(b for b in app.button if b.label == "Lancer le crible").click().run(timeout=30)
    assert not app.exception and app.success
