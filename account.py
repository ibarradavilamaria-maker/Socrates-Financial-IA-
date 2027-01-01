"""Snapshot de cuenta: solo lectura, MT5 si esta disponible o fixture DEMO sintetico.

Nunca envia ordenes. Si MT5 falla, cae a DEMO y lo deja registrado como evento.
"""
from __future__ import annotations

import json
from typing import Any

from core.config import ROOT, settings
from core.state import log_event


def _mt5_snapshot() -> dict[str, Any]:
    import MetaTrader5 as mt5

    if not mt5.initialize():
        raise RuntimeError(f"MT5 no conectado (error {mt5.last_error()})")
    try:
        info = mt5.account_info()
        if info is None:
            raise RuntimeError("MT5 no devolvio account_info")
        positions = mt5.positions_get() or ()
        pos = [
            {
                "symbol": p.symbol,
                "type": "BUY" if p.type == mt5.POSITION_TYPE_BUY else "SELL",
                "volume": float(p.volume),
                "profit": float(p.profit),
            }
            for p in positions
        ]
        margin = float(info.margin)
        equity = float(info.equity)
        return {
            "modo": "MT5_SOLO_LECTURA",
            "nota": "Cuenta leida de MT5. El sistema no envia ordenes.",
            "balance": float(info.balance),
            "equity": equity,
            "profit": float(info.profit),
            "margin": margin,
            "margin_free": float(info.margin_free),
            "margin_level_pct": float(info.margin_level) if info.margin_level else (equity / margin * 100 if margin else None),
            "positions": pos,
        }
    finally:
        mt5.shutdown()


def _demo_snapshot() -> dict[str, Any]:
    rel = settings().get("demo_account_file", "data/demo_account.json")
    path = ROOT / rel
    with path.open("r", encoding="utf-8") as f:
        snap = json.load(f)
    if snap.get("margin_level_pct") is None and snap.get("margin"):
        snap["margin_level_pct"] = snap["equity"] / snap["margin"] * 100
    return snap


def get_snapshot() -> dict[str, Any]:
    source = settings().get("account_source", "demo")
    if source == "mt5":
        try:
            snap = _mt5_snapshot()
        except Exception as exc:
            snap = _demo_snapshot()
            snap["nota"] = f"MT5 no disponible ({exc}). Se usa DEMO sintetico."
            log_event("vigilante", "fuente_datos", f"MT5 no disponible, se usa DEMO: {exc}", severity="media")
    else:
        snap = _demo_snapshot()
    snap["account_source"] = source
    _ml = snap.get("margin_level_pct")
    _ml_txt = f"{round(float(_ml), 2)}%" if _ml is not None else "N/A"
    _free = snap.get("margin_free")
    _free_txt = round(float(_free), 2) if _free is not None else "N/A"
    log_event(
        "vigilante",
        "snapshot_cuenta",
        f"Snapshot de cuenta ({snap['modo']}): Margin Level {_ml_txt}, "
        f"margen libre {_free_txt}",
        data={"modo": snap["modo"], "margin_level_pct": snap.get("margin_level_pct"),
              "margin_free": snap.get("margin_free"), "equity": snap.get("equity"),
              "margin": snap.get("margin")},
    )
    return snap
