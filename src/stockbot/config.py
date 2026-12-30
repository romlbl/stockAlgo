import os
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field


class Config(BaseModel):
    model_config = ConfigDict(extra="forbid")  # une faute de frappe lève une erreur

    market: str
    benchmark: str
    monthly_budget_eur: float = Field(ge=0)
    watchlist_max: int = Field(gt=0)
    analyses_per_day_max: int = Field(gt=0)
    screen_filter: str
    crible_data_url: str
    min_dollar_volume: float = Field(ge=0)
    max_price_age_days: int = Field(gt=0)
    gemini_model: str = "gemini-helium"
    gemini_fallbacks: list[str] = ["gemini-3.8-flash", "gemini-3.5-flash-lite",
                                   "gemini-3.1-flash-lite"]
    ollama_url: str = "http://ollama:11434"
    extract_model: str = "granite4.1:8b"
    extract_max_docs: int = Field(default=20, gt=0)
    extract_max_chunks: int = Field(default=8, gt=0)


def load_config(path: str | Path = "config.yaml") -> Config:
    return Config(**yaml.safe_load(Path(path).read_text(encoding="utf-8")))


def data_dir() -> Path:
    path = Path(os.getenv("STOCKBOT_DATA", "data/bot"))
    path.mkdir(parents=True, exist_ok=True)
    return path
