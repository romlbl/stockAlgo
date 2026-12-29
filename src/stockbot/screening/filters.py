from datetime import date
from statistics import median


def is_liquid(bars: list[dict], min_dollar_volume: float, max_age_days: int, today: date) -> bool:
    recent = [b for b in bars[-60:] if b.get("close") and b.get("volume") is not None]
    if len(recent) < 40:
        return False
    if (today - date.fromisoformat(recent[-1]["date"])).days > max_age_days:
        return False
    return median(b["close"] * b["volume"] for b in recent) >= min_dollar_volume
