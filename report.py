"""Informe determinista de lo ocurrido desde la ultima visita."""
from __future__ import annotations

from core.state import get_events, last_seen, set_last_seen, now_iso

_SEVERIDAD = {"alta": "[ALTA]", "media": "[MEDIA]", "baja": "[BAJA]", "info": ""}


def build_report(*, mark_seen: bool = False, limit: int = 200) -> str:
    since = last_seen()
    events = get_events(limit=limit, since=since)
    if mark_seen:
        set_last_seen(now_iso())

    if not events:
        if since:
            return "No hay eventos nuevos desde tu ultima visita."
        return "Aun no hay eventos registrados. Ejecuta la guarda diaria del Vigilante para empezar."

    lineas = [
        f"Informe de actividad ({len(events)} evento{'s' if len(events) != 1 else ''})",
        f"Desde: {since or 'el inicio'}",
        "",
    ]
    for e in events:
        tag = _SEVERIDAD.get(e["severity"], "")
        sim = f" · {e['symbol']}" if e.get("symbol") else ""
        pref = f"{tag} {e['agent']}".strip()
        lineas.append(f"- {pref}{sim}: {e['message']} ({e['ts'][:19].replace('T', ' ')})")
    return "\n".join(lineas)
