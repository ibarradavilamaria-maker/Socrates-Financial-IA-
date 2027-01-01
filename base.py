"""Contrato minimo de agente."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class AgentSpec:
    id: str
    titulo: str
    estado: str
    rol: str
    permisos: list[str] = field(default_factory=list)
    descripcion: str = ""


class Agent:
    spec: AgentSpec

    def respond(self, message: str) -> str:
        raise NotImplementedError
