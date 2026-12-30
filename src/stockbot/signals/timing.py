from statistics import mean


def rsi(closes: list[float], period: int = 14) -> float:
    changes = [b - a for a, b in zip(closes[-period - 1:], closes[-period:])]
    gains = sum(c for c in changes if c > 0)
    losses = -sum(c for c in changes if c < 0)
    return 100.0 if losses == 0 else 100 - 100 / (1 + gains / losses)


def timing_problems(bars: list[dict]) -> list[str]:
    """Liste vide : le moment est jugé favorable."""
    bars = [b for b in bars if b["close"] and b["volume"] is not None]
    if len(bars) < 200:
        return ["historique trop court"]
    closes = [b["close"] for b in bars]
    volumes = [b["volume"] for b in bars]
    average50, average200 = mean(closes[-50:]), mean(closes[-200:])
    problems = []
    if not closes[-1] > average50 > average200:
        problems.append("pas de tendance haussière")
    if mean(volumes[-20:]) < 0.8 * mean(volumes[-60:]):
        problems.append("volumes en baisse")
    if rsi(closes) >= 70 or closes[-1] > 1.15 * average50:
        problems.append("surchauffe")
    return problems
