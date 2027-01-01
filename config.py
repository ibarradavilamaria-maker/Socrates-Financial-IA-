"""Carga de configuracion YAML de Socrates Financial IA."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent.parent


def load_yaml(rel_path: str) -> dict | list:
    path = ROOT / rel_path
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


@lru_cache(maxsize=None)
def settings() -> dict:
    return load_yaml("config/settings.yaml")


@lru_cache(maxsize=None)
def models_config() -> dict:
    return load_yaml("config/models.yaml")


@lru_cache(maxsize=None)
def agents_config() -> list[dict]:
    return load_yaml("config/agents.yaml")


@lru_cache(maxsize=None)
def risk_limits() -> dict:
    return load_yaml("config/risk_limits.yaml")


@lru_cache(maxsize=None)
def universe_config() -> dict:
    data = load_yaml("config/universe.yaml")
    if not isinstance(data, dict):
        return {"empresas": [], "industrias": []}
    data.setdefault("empresas", [])
    data.setdefault("industrias", [])
    return data
