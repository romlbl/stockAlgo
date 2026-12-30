"""Worker : planifie le crible et exécute les tâches inscrites en base."""
import logging

from apscheduler.schedulers.blocking import BlockingScheduler
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session

from stockbot.agents.analyze import main as analyze
from stockbot.agents.extract import main as extract
from stockbot.db.models import Task
from stockbot.db.session import make_engine
from stockbot.logs import setup_logging
from stockbot.screening.run import main as screen
from stockbot.signals.run import main as signals
from stockbot.sources.sec import main as collect

log = logging.getLogger(__name__)
HANDLERS = {"screen": screen, "collect": collect, "extract": extract, "analyze": analyze, "signals": signals}


def enqueue(engine: Engine, kind: str) -> None:
    with Session(engine) as session, session.begin():
        waiting = session.scalar(
            select(Task.id).where(Task.kind == kind, Task.status.in_(["pending", "running"])).limit(1)
        )
        if waiting is None:
            session.add(Task(kind=kind))


def run_pending(engine: Engine, handlers: dict = HANDLERS) -> None:
    with Session(engine) as session:
        for task in session.scalars(select(Task).where(Task.status == "pending").order_by(Task.id)).all():
            kind, _, argument = task.kind.partition(":")
            if kind not in handlers:
                continue  # tâche destinée à un autre processus
            task.status = "running"
            session.commit()
            try:
                handlers[kind](*([argument] if argument else []))
                task.status = "done"
            except Exception as exc:  # une tâche en échec ne doit pas arrêter le worker
                log.exception("Tâche %s en échec", task.kind)
                task.status, task.error = "failed", f"{type(exc).__name__}: {exc}"
            session.commit()


def recover(engine: Engine) -> None:
    """Après un arrêt brutal, les tâches restées « running » sont marquées en échec."""
    with Session(engine) as session, session.begin():
        session.execute(update(Task).where(Task.status == "running")
                        .values(status="failed", error="Interrompue par un redémarrage"))


def main() -> None:
    setup_logging()
    engine = make_engine()
    recover(engine)
    enqueue(engine, "screen")  # un premier passage au démarrage
    enqueue(engine, "collect")  # traité après le crible
    scheduler = BlockingScheduler(timezone="UTC")
    scheduler.add_job(enqueue, "cron", hour=6, args=[engine, "screen"],
                      misfire_grace_time=3600, coalesce=True)
    scheduler.add_job(enqueue, "cron", hour="7,13,19,23", args=[engine, "collect"],
                      misfire_grace_time=3600, coalesce=True)
    scheduler.add_job(run_pending, "interval", seconds=10, args=[engine])
    log.info("Worker démarré, crible chaque jour à 6 h UTC")
    scheduler.start()


if __name__ == "__main__":
    main()
