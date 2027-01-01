"""Vigilante: guardas diarias de riesgo (determinista, sin LLM, no opera).

Guarda 1: Margin Level >= 150%.
Guarda 2: margen libre suficiente para abrir cortos de cobertura que eviten
          que el Margin Level caiga por debajo de 140%.

El calculo de la cobertura es PROVISIONAL: usa el margen medio por lote de las
posiciones actuales como proxy hasta definir con el operador contratos, nocional
y tarifas reales de margen del broker.
"""
from __future__ import annotations

from typing import Any

from agents.base import Agent, AgentSpec
from core.config import risk_limits
from core.state import log_event
from tools.account import get_snapshot

SPEC = AgentSpec(
    id="vigilante",
    titulo="Vigilante",
    estado="activo",
    rol="Guardas diarias de riesgo de cuenta (Margin Level y margen libre para cobertura).",
    permisos=["analizar", "leer_cuenta"],
    descripcion="Revisa el estado de la cuenta y avisa; no opera.",
)


def evaluate(snapshot: dict[str, Any], limits: dict[str, Any] | None = None) -> dict[str, Any]:
    lim = limits or risk_limits()
    alerta = float(lim["margin_level_alerta_pct"])
    floor = float(lim["margin_floor_pct"])
    cob = lim.get("cobertura", {})
    ratio = float(cob.get("ratio_exposicion_neta", 1.0))
    margen_por_notional = float(cob.get("margen_por_notional", 0.01))
    estres = float(cob.get("estres_precio_pct", 0.0))

    ml = snapshot.get("margin_level_pct")
    equity = float(snapshot.get("equity") or 0)
    margin = float(snapshot.get("margin") or 0)
    free = snapshot.get("margin_free")
    positions = snapshot.get("positions") or []

    # Guarda 1
    ok_alerta = ml is not None and float(ml) >= alerta
    guarda_1 = {
        "nombre": "Margin Level minimo",
        "regla": f"Margin Level >= {alerta:g}%",
        "valor": round(float(ml), 2) if ml is not None else None,
        "cumplida": ok_alerta,
    }

    # Guarda 2: estimacion provisional de la cobertura
    volume_total = sum(abs(float(p.get("volume", 0))) for p in positions)
    exposicion_neta = sum(
        float(p.get("volume", 0)) * (1 if str(p.get("type", "")).upper().startswith("BUY") else -1)
        for p in positions
    )
    vol_cobertura = abs(exposicion_neta) * ratio
    # Proxy 1: margen medio observado por lote abierto
    margen_medio_por_lote = margin / volume_total if volume_total > 0 else 0.0
    # Proxy 2: margen por notional (referencia declarada en config)
    margen_cobertura = max(
        vol_cobertura * margen_medio_por_lote,
        vol_cobertura * margen_por_notional,
    ) * (1 + estres)
    margen_proyectado = margin + margen_cobertura
    ml_proyectado = equity / margen_proyectado * 100 if margen_proyectado > 0 else None
    libre_suficiente = free is not None and float(free) >= margen_cobertura
    floor_cumplido = ml_proyectado is not None and ml_proyectado >= floor

    guarda_2 = {
        "nombre": "Margen libre para cobertura",
        "regla": f"margen libre >= margen del corto y Margin Level proyectado >= {floor:g}%",
        "margen_libre": round(float(free), 2) if free is not None else None,
        "volumen_cobertura_estimado": round(vol_cobertura, 4),
        "margen_cobertura_estimado": round(margen_cobertura, 2),
        "margin_level_proyectado_pct": round(ml_proyectado, 2) if ml_proyectado is not None else None,
        "cumplida": bool(libre_suficiente and floor_cumplido),
        "nota": "Estimacion PROVISIONAL: requiere definir contratos, nocional y margen real del broker.",
    }

    severidad = "alta" if (not ok_alerta or not guarda_2["cumplida"]) else "ok"
    return {
        "modo": snapshot.get("modo"),
        "severidad": severidad,
        "guardas": [guarda_1, guarda_2],
    }


def format_resultado(snapshot: dict[str, Any], res: dict[str, Any]) -> str:
    g1, g2 = res["guardas"]
    estado = "ALERTA" if res["severidad"] == "alta" else "OK"
    lineas = [
        f"[{estado}] Vigilante diario - {snapshot.get('modo')} - MODO DEMO (sin ordenes)",
        f"1. {g1['nombre']}: {g1['regla']} -> actual {g1['valor']}% "
        f"({'cumple' if g1['cumplida'] else 'NO CUMPLE'})",
        f"2. {g2['nombre']}: {g2['regla']}",
        f"   margen libre {g2['margen_libre']} | corto estimado {g2['volumen_cobertura_estimado']} lots "
        f"| margen requerido ~{g2['margen_cobertura_estimado']} "
        f"| Margin Level proyectado {g2['margin_level_proyectado_pct']}% "
        f"({'cumple' if g2['cumplida'] else 'NO CUMPLE'})",
        f"   Nota: {g2['nota']}",
    ]
    return "\n".join(lineas)


def run_guard(*, registrar: bool = True) -> dict[str, Any]:
    snap = get_snapshot()
    res = evaluate(snap)
    texto = format_resultado(snap, res)
    if registrar:
        g1, g2 = res["guardas"]
        resumen = (
            f"Guarda diaria {'ALERTA' if res['severidad'] == 'alta' else 'OK'}: "
            f"Margin Level {g1['valor']}% (regla {g1['regla']}) | "
            f"cobertura estimada {g2['margen_cobertura_estimado']} -> "
            f"ML proyectado {g2['margin_level_proyectado_pct']}% "
            f"(regla {g2['regla']}). Calculo de cobertura PROVISIONAL."
        )
        log_event(
            "vigilante",
            "guarda_diaria",
            resumen,
            severity="alta" if res["severidad"] == "alta" else "baja",
            data={"snapshot": snap, "resultado": res, "texto_completo": texto},
        )
    return {"snapshot": snap, "resultado": res, "texto": texto}


class VigilanteAgent(Agent):
    spec = SPEC

    def respond(self, message: str) -> str:
        return run_guard()["texto"]
