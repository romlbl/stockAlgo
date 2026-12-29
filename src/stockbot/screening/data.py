"""Fichiers publiés par crible pour son site : scores et environ 400 jours de cours."""
import json
import re
import shutil
import tarfile
import tempfile
import time
from pathlib import Path, PurePosixPath

import duckdb
import httpx

WANTED = re.compile(r"(manifest\.json|snapshot\.parquet|prices-[\w-]+\.parquet)")
SCHEMA = 2  # format connu ; une autre valeur arrête le bot plutôt que de lire de travers


def extract(archive: Path, target: Path) -> None:
    """Remplace target par les seuls fichiers utiles de l'archive."""
    target.parent.mkdir(parents=True, exist_ok=True)
    new = Path(tempfile.mkdtemp(dir=target.parent))
    try:
        with tarfile.open(archive) as tar:
            for member in tar:
                name = PurePosixPath(member.name).name  # ignore les chemins de l'archive
                if member.isfile() and WANTED.fullmatch(name):
                    with tar.extractfile(member) as src, open(new / name, "wb") as dst:
                        shutil.copyfileobj(src, dst)
        schema = json.loads((new / "manifest.json").read_text())["schema"]
        if schema != SCHEMA:
            raise RuntimeError(f"Format de données inconnu : {schema}")
        shutil.rmtree(target, ignore_errors=True)
        new.rename(target)
    finally:
        shutil.rmtree(new, ignore_errors=True)


def refresh(url: str, target: Path, max_age_hours: float = 20) -> None:
    manifest = target / "manifest.json"
    if manifest.exists():
        generated = json.loads(manifest.read_text())["generated_at"]
        if time.time() - generated < max_age_hours * 3600:
            return
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "site-data.tar.gz"
        with httpx.stream("GET", url, follow_redirects=True, timeout=120) as response:
            response.raise_for_status()
            with open(archive, "wb") as f:
                for chunk in response.iter_bytes():
                    f.write(chunk)
        extract(archive, target)


class CribleData:
    def __init__(self, folder: Path):
        self.folder = folder
        self.db = duckdb.connect()

    def screen(self, market: str, condition: str, limit: int = 100) -> list[dict]:
        # condition vient de ton config.yaml, jamais d'un document téléchargé
        cursor = self.db.execute(
            f"SELECT symbol, name, sector, composite_rank "
            f"FROM read_parquet('{self.folder}/snapshot.parquet') "
            f"WHERE country = ? AND main_listing AND ({condition}) "
            f"ORDER BY composite_rank DESC NULLS LAST, symbol LIMIT {int(limit)}",
            [market],
        )
        columns = [c[0] for c in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def prices(self, symbols: list[str]) -> dict[str, list[dict]]:
        rows = self.db.execute(
            f"SELECT symbol, CAST(date AS VARCHAR), CAST(close AS DOUBLE), CAST(volume AS DOUBLE) "
            f"FROM read_parquet('{self.folder}/prices-*.parquet') "
            f"WHERE list_contains(?, symbol) ORDER BY symbol, date",
            [symbols],
        ).fetchall()
        bars: dict[str, list[dict]] = {}
        for symbol, day, close, volume in rows:
            bars.setdefault(symbol, []).append({"date": day, "close": close, "volume": volume})
        return bars
