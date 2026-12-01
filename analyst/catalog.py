"""Loads the question catalog (analyst/catalog.yaml)."""
from pathlib import Path
import yaml

_PATH = Path(__file__).with_name("catalog.yaml")


def load():
    with open(_PATH, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    for q in data["questions"]:
        q.setdefault("requires", [])
        q.setdefault("min_days", 0)
        q.setdefault("min_rows", 30)
    return data
