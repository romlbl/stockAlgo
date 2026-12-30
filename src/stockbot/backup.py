"""Copie cohérente de la base, une par jour, les 7 dernières sont gardées."""
import logging
import sqlite3
from datetime import date
from pathlib import Path

from stockbot.config import data_dir

log = logging.getLogger(__name__)


def backup(folder: Path | None = None, keep: int = 7) -> Path:
    folder = folder or data_dir()
    target_dir = folder / "sauvegardes"
    target_dir.mkdir(exist_ok=True)
    target = target_dir / f"stockbot-{date.today()}.db"
    source, copy = sqlite3.connect(folder / "stockbot.db"), sqlite3.connect(target)
    try:
        source.backup(copy)  # sûr même si l'interface lit la base
    finally:
        source.close()
        copy.close()
    for old in sorted(target_dir.glob("stockbot-*.db"))[:-keep]:
        old.unlink()
    log.info("Sauvegarde : %s", target.name)
    return target
