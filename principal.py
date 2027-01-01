"""Principal: chat general y enrutamiento a los agentes activos.

Las guardas de riesgo y los datos del sistema son deterministas. Las preguntas
de capacidades y las abiertas las piensa el modelo de razonamiento elegido
(p. ej. Groq); la respuesta definida queda solo como respaldo si no responde.
"""
from __future__ import annotations

import re

from agents.base import Agent, AgentSpec
from agents.vigilante import run_guard
from core.config import ROOT, agents_config, models_config, settings
from core.report import build_report
from core.state import add_message, get_events, log_event
from llm.router import chat_razonamiento
from tools.registry import list_tools

SPEC = AgentSpec(
    id="principal",
    titulo="Principal",
    estado="activo",
    rol="Enruta la conversacion al agente correspondiente y mantiene el hilo general.",
    permisos=["analizar", "leer_eventos"],
    descripcion="Tu chat general. Decide con quien hablar.",
)

_GUARDA_RE = re.compile(
    r"(?i)\b(margen|margin level|cobertura|corto|cortos|vigilante|guarda|estado de la cuenta|saldo|equity)\b"
)
_CAPACIDADES_RE = re.compile(
    r"(?i)\b(que puedes hacer|que puedes hacer por mi|en que me puedes ayudar|que sabes hacer|tus capacidades)\b"
)
_IDENTIDAD_RE = re.compile(
    r"(?i)\b(que modelo|con que modelo|que proveedor|con quien estoy|quien eres|que ia eres|modelo actual|que modelo estamos utilizando)\b"
)
_AGENTES_RE = re.compile(r"(?i)\b(agentes|que puedes hacer|capacidades)\b")
_HERRAMIENTAS_RE = re.compile(r"(?i)\bherramientas\b")
_PLAYBOOK_RE = re.compile(r"(?i)\b(playbook|reglas|calendario|que haces cada dia|semana|mes)\b")
_INFORME_RE = re.compile(r"(?i)\b(informe|actividad|que paso|que has hecho)\b")


def _system_prompt() -> str:
    activos = ", ".join(a["id"] for a in agents_config() if a.get("estado") == "activo")
    return (
        "Eres el Principal de Socrates Financial IA. MODO DEMO: no envias ordenes. "
        "Responde en espanol en 2 o 3 frases, sin inventar datos de cuenta ni de mercado. "
        f"Agentes activos: {activos}. "
        "Si una regla o fuente aun no esta definida, dilo y no la adivines."
    )


def _system_prompt_capacidades() -> str:
    agentes = "\n".join(
        f"- {a['id']} ({a['estado']}): {a['rol']}" for a in agents_config()
    )
    herramientas = ", ".join(t["nombre"] for t in list_tools())
    return (
        "Eres el Principal de Socrates Financial IA. MODO DEMO: no envias ordenes. "
        "El usuario te pregunta que puedes hacer por el. Piensa tu respuesta y redactala tu: "
        "explica en espanol, breve y claro, que puedes hacer HOY y que esta pendiente de "
        "construir con el. Se honesto: no afirmes que algo esta listo si su estado es pendiente. "
        "No inventes funciones nuevas. Incluye ejemplos de como pedirte las cosas.\n\n"
        f"Agentes:\n{agentes}\nHerramientas: {herramientas}"
    )


def _respuesta_identidad() -> str:
    """Identidad real con datos del sistema: preferencia aplicada y ultima respuesta registrada."""
    import os
    cfg = models_config()
    defaults = cfg.get("_defaults", {}) or {}
    principal = None
    try:
        import yaml
        pref = yaml.safe_load((ROOT / "config" / "model_preference.yaml").read_text(encoding="utf-8"))
        principal = (pref or {}).get("principal") if isinstance(pref, dict) else None
    except Exception:
        principal = None
    if not principal or principal == "ninguno":
        elegido = "ninguno seleccionado (solo determinista + Ollama de busqueda)"
    else:
        entry = defaults.get(principal, {})
        env_name = entry.get("api_key_env", "")
        clave = "si" if env_name and os.environ.get(env_name) else "no"
        elegido = f"{principal} / {entry.get('model', '?')} (clave guardada: {clave})"
    ultima = "todavia ninguna respuesta de modelo registrada"
    for e in reversed(get_events(limit=30)):
        if e["kind"] in ("respuesta", "respuesta_capacidades") and e.get("data"):
            d = e["data"]
            ultima = f"{d.get('provider')}/{d.get('model')} a las {e['ts'][:19].replace('T', ' ')}"
            break
    return (
        f"Proveedor principal aplicado: {elegido}.\n"
        f"Ultima respuesta real de un modelo: {ultima} (verificable en la pestana Actividad).\n"
        "Si el principal falla, la cadena salta al siguiente proveedor; por eso el modelo "
        "que responde puede no ser siempre el principal. Esta identidad sale del registro "
        "del sistema, no de lo que el modelo crea ser."
    )


def _respuesta_sistema(message: str) -> str | None:
    if _CAPACIDADES_RE.search(message):
        return (
            "Hoy puedo hacer esto por ti, en MODO DEMO y sin enviar ordenes:\n"
            "- Revisar tu cuenta MT5 en solo lectura: Margin Level frente a tu guarda del 150% y "
            "margen libre para la cobertura del 140% (escribe «revisa el margen»).\n"
            "- Contarte que ha pasado desde tu ultima visita: informe y registro de actividad "
            "(«que paso»).\n"
            "- Mostrarte tu calendario operativo y tus reglas tal como las formulamos "
            "(«que hago cada dia/semana/mes», pestana Calendario).\n"
            "- Explicarte agentes, herramientas y modelos configurados («que agentes tienes», "
            "«que herramientas tienes»); las claves se guardan desde la pestana Modelos.\n\n"
            "Pendiente, para ir construyendo contigo: especialista ORCL por empresa, agente "
            "econometrico (tendencia, volatilidad, probabilidades), rotacion semanal y "
            "comparativas mensuales de portafolio, creador de herramientas y ejecutor en demo.\n"
            "Las preguntas abiertas de operativa las responde el modelo externo que tu elijas "
            "en Modelos; sin elegir ninguno, respondo solo con lo determinista de arriba."
        )
    if _AGENTES_RE.search(message):
        lineas = ["Agentes declarados:"]
        for a in agents_config():
            lineas.append(f"- {a['titulo']} ({a['estado']}): {a['rol']}")
        return "\n".join(lineas)
    if _HERRAMIENTAS_RE.search(message):
        return "Herramientas registradas:\n" + "\n".join(
            f"- {t['nombre']} [{', '.join(t['permisos'])}]: {t['descripcion']}"
            for t in list_tools()
        )
    if _PLAYBOOK_RE.search(message):
        return (
            "Diario: Margin Level >= 150% y margen libre suficiente para cobertura sin bajar de 140%. "
            "Semanal: propuesta de rotacion y coberturas frente al MarketWatch. "
            "Mensual: comparativa contra indices globales y portafolios Michaud/elipticos. "
            "Detalle completo en la pestana Calendario (memory/playbook.md); es un borrador a pulir contigo."
        )
    if _INFORME_RE.search(message):
        return build_report(mark_seen=True)
    return None


class PrincipalAgent(Agent):
    spec = SPEC

    def respond(self, message: str) -> str:
        add_message("principal", "user", message)

        # 1. Guardas de riesgo -> Vigilante (determinista, instantaneo)
        if _GUARDA_RE.search(message):
            res = run_guard()
            add_message("principal", "assistant", res["texto"])
            log_event("principal", "derivacion", "Derivado al Vigilante (guarda diaria de margen)",
                      severity="info", data={"agente_destino": "vigilante"})
            return res["texto"]

        # 2. Capacidades e identidad -> que piense el modelo elegido, con su
        #    proveedor/modelo ya inyectado por el router. Nada de plantilla.
        #    La respuesta definida de _respuesta_sistema es solo el respaldo.
        if _CAPACIDADES_RE.search(message):
            resp = chat_razonamiento(_system_prompt_capacidades(), message)
            if resp.ok:
                add_message("principal", "assistant", resp.text)
                log_event("principal", "respuesta_capacidades",
                          f"Respuesta de capacidades pensada via {resp.provider}/{resp.model}",
                          severity="info", data={"provider": resp.provider, "model": resp.model})
                return resp.text
            log_event("principal", "capacidades_sin_modelo",
                      resp.error or "sin modelo",
                      severity="media", data={"provider": resp.provider, "model": resp.model})

        # 3. Resto de preguntas del sistema -> respuesta directa, sin LLM
        directa = _respuesta_sistema(message)
        if directa is not None:
            add_message("principal", "assistant", directa)
            log_event("principal", "consulta_sistema", "Respuesta directa sobre el sistema")
            return directa

        # 4. Resto -> cadena de modelos de razonamiento (el elegido primero, con respaldo)
        resp = chat_razonamiento(_system_prompt(), message)
        if resp.ok:
            texto = resp.text
            log_event("principal", "respuesta", f"Respuesta via {resp.provider}/{resp.model}",
                      severity="info", data={"provider": resp.provider, "model": resp.model})
        else:
            texto = (
                "Los proveedores de razonamiento no llegaron a responder (el detalle va abajo; "
                "en la pestana Modelos ves que clave esta guardada en cada caso). "
                f"Detalle: {resp.error}\n"
                "Ollama local queda reservado para tareas de busqueda y extraccion, no para razonar.\n\n"
                "Mientras tanto puedo responder al instante sobre agentes, herramientas, calendario "
                "e informe, o ejecutar las guardas del Vigilante (escribe «revisa el margen»)."
            )
            log_event("principal", "modelo_razonamiento_no_configurado",
                      resp.error or "modelo de razonamiento no configurado",
                      severity="media", data={"provider": resp.provider, "model": resp.model})
        add_message("principal", "assistant", texto)
        return texto
