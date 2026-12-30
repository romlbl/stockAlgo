from stockbot.backup import backup
from stockbot.db.session import make_engine


def test_backup_keeps_recent_copies(tmp_path):
    make_engine(tmp_path / "stockbot.db")
    (tmp_path / "sauvegardes").mkdir()
    for day in range(1, 10):
        (tmp_path / "sauvegardes" / f"stockbot-2026-01-0{day}.db").touch()
    target = backup(tmp_path)
    assert target.stat().st_size > 0
    assert len(list((tmp_path / "sauvegardes").glob("*.db"))) == 7
