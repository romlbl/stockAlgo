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


def load_config(path: str | Path = "config.yaml") -> Config:
    return Config(**yaml.safe_load(Path(path).read_text(encoding="utf-8")))


def data_dir() -> Path:
    path = Path(os.getenv("STOCKBOT_DATA", "data/bot"))
    path.mkdir(parents=True, exist_ok=True)
    return path
