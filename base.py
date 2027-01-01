"""Interfaz comun de proveedores de modelo."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class LLMResponse:
    ok: bool
    text: str
    provider: str
    model: str
    error: str | None = None


class Provider:
    name = "base"

    def __init__(self, model: str):
        self.model = model

    def chat(self, system: str, user: str) -> LLMResponse:
        raise NotImplementedError
