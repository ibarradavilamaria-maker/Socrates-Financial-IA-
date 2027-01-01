"""Registro de agentes activos, a partir de config/agents.yaml."""
from __future__ import annotations

from agents.base import Agent
from agents.principal import PrincipalAgent
from agents.vigilante import VigilanteAgent
from core.config import agents_config

_CLASES: dict[str, type[Agent]] = {
    "principal": PrincipalAgent,
    "vigilante": VigilanteAgent,
}


def get_active_agents() -> dict[str, Agent]:
    return {
        a["id"]: _CLASES[a["id"]]()
        for a in agents_config()
        if a.get("estado") == "activo" and a["id"] in _CLASES
    }


def get_agent(agent_id: str) -> Agent | None:
    return get_active_agents().get(agent_id)
