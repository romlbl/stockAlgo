import json
import tarfile
from datetime import date

import duckdb
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from stockbot.config import load_config
from stockbot.db.models import WatchlistEntry
from stockbot.db.session import make_engine
from stockbot.screening.data import CribleData, extract
from stockbot.screening.run import run_screen

TODAY = date(2026, 12, 29)


def fake_data(tmp_path, symbols, schema=2):
    src = tmp_path / "src"
    src.mkdir(exist_ok=True)
    (src / "manifest.json").write_text(json.dumps({"schema": schema, "generated_at": 0}))
    values = ",".join(f"('{s}')" for s in symbols)
    db = duckdb.connect()
    db.execute(
        f"COPY (SELECT s symbol, s \"name\", 'x' sector, 'US' country, true main_listing, "
        f"90 composite_rank, 8 piotroski_f, -1 zmijewski_score FROM (VALUES {values}) t(s)) "
        f"TO '{src}/snapshot.parquet'"
    )
    db.execute(
        f"COPY (SELECT s symbol, DATE '{TODAY}' - CAST(i AS INTEGER) \"date\", 100.0 \"close\", "
        f"CASE WHEN s = 'THIN' THEN 10.0 ELSE 1e5 END volume "
        f"FROM (VALUES {values}) t(s), range(60) r(i)) TO '{src}/prices-00.parquet'"
    )
    archive = tmp_path / "a.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(src, arcname="site-data")
    extract(archive, tmp_path / "crible")
    return CribleData(tmp_path / "crible")


def test_screen_updates_watchlist(tmp_path):
    engine = make_engine(tmp_path / "t.db")
    config = load_config()
    source = fake_data(tmp_path, ["AAA", "BBB", "THIN"])
    assert run_screen(config, source, engine, TODAY) == ["AAA", "BBB"]
    run_screen(config, fake_data(tmp_path, ["BBB"]), engine, TODAY)
    with Session(engine) as session:
        entries = session.scalars(select(WatchlistEntry)).all()
        assert len(entries) == 2
        assert sum(e.removed_at is None for e in entries) == 1


def test_unknown_format_is_rejected(tmp_path):
    with pytest.raises(RuntimeError):
        fake_data(tmp_path, ["AAA"], schema=3)
