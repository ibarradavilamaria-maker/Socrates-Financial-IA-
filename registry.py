"""Registro de herramientas con permisos explicitos.

Ninguna herramienta de ejecucion de ordenes esta registrada todavia (modo demo).
"""
from __future__ import annotations

from tools import account

TOOLS = {
    "account_snapshot": {
        "permisos": ["leer_cuenta"],
        "descripcion": "Lee el estado de la cuenta (MT5 solo lectura o fixture DEMO).",
        "func": account.get_snapshot,
    },
    "event_log": {
        "permisos": ["leer_eventos"],
        "descripcion": "Devuelve el registro unificado de eventos.",
        "func": None,  # se resuelve en core.state para evitar import circular
    },
}


def list_tools() -> list[dict]:
    return [
        {"nombre": k, "permisos": v["permisos"], "descripcion": v["descripcion"]}
        for k, v in TOOLS.items()
    ]
