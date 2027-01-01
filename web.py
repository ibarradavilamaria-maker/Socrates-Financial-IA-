"""Interfaz visual Gradio: informe al abrir + una ventana por agente + chat.

Arrancar:
  python -m ui.web
"""
from __future__ import annotations

import gradio as gr

from agents.principal import PrincipalAgent
from agents.vigilante import evaluate, format_resultado, run_guard
from core.config import ROOT, agents_config, models_config, settings, universe_config
from core.report import build_report
from core.state import clear_messages, get_events, get_messages, log_event
from tools.account import get_snapshot
from tools.registry import list_tools


def _informe() -> str:
    """Se llama al abrir la pagina: marca la ultima visita despues de leer los eventos."""
    return build_report(mark_seen=True)


def _msg(role: str, text: str) -> dict:
    # Gradio 6 espera content como lista de partes, no como string plano
    return {"role": role, "content": [{"type": "text", "text": text}]}


def _modelo_actual_texto() -> str:
    cfg = models_config()
    defaults = cfg.get("_defaults", {}) or {}
    principal = None
    try:
        from core.config import load_yaml
        pref = load_yaml("config/model_preference.yaml")
        principal = (pref or {}).get("principal") if isinstance(pref, dict) else None
    except Exception:
        principal = None
    if not principal or principal == "ninguno":
        return ("ninguno seleccionado (solo determinista + Ollama de busqueda); "
                "elige uno en la pestana Modelos")
    entry = defaults.get(principal, {})
    clave = _clave_presente(entry.get("api_key_env", "")) if entry.get("api_key_env") else "?"
    respaldo = ", ".join(e.get("provider", "") for e in (cfg.get("cadena_razonamiento") or []))
    return (f"**{principal}** ({entry.get('model', '?')}) · clave: {clave} · "
            f"respaldo: {respaldo}")


def _proveedor_actual() -> str:
    try:
        from core.config import load_yaml
        pref = load_yaml("config/model_preference.yaml")
        principal = (pref or {}).get("principal") if isinstance(pref, dict) else None
        return principal or "ninguno"
    except Exception:
        return "ninguno"


def _limpiar_chat() -> list:
    clear_messages("principal")
    log_event("principal", "chat_limpiado", "Conversacion del Principal vaciada por el usuario")
    return []


def _responder(message: str, history: list[dict]) -> tuple[str, list[dict]]:
    reply = PrincipalAgent().respond(message)
    return "", (history + [_msg("user", message), _msg("assistant", reply)])


def _guarda() -> str:
    return run_guard()["texto"]


def _clave_presente(env_name: str) -> str:
    import os
    if env_name and (os.environ.get(env_name) or _leer_claves_locales().get(env_name)):
        return "si"
    return "no"


MODELOS_HEADERS = ["Perfil", "Proveedor", "Modelo", "Clave", "Uso"]


def _modelos_rows():
    cfg = models_config()
    rows = []
    for nombre, perfil in (cfg.get("perfiles") or {}).items():
        rows.append([
            nombre,
            perfil.get("provider", ""),
            perfil.get("model", ""),
            _clave_presente(perfil.get("api_key_env", "")) if perfil.get("api_key_env") else "-",
            perfil.get("descripcion", ""),
        ])
    for i, entry in enumerate(cfg.get("cadena_razonamiento") or [], 1):
        rows.append([
            f"cadena #{i}",
            entry.get("provider", ""),
            entry.get("model", ""),
            _clave_presente(entry.get("api_key_env", "")),
            "Respaldo de razonamiento (se usa si el anterior falta o falla)",
        ])
    return rows


def _aplicar_preferencia(provider: str) -> str:
    import yaml
    path = ROOT / "config" / "model_preference.yaml"
    with path.open("w", encoding="utf-8") as f:
        yaml.safe_dump({"principal": provider}, f, allow_unicode=True, sort_keys=False)
    log_event("principal", "modelo_preferido",
              f"Proveedor principal de operativa elegido en la interfaz: {provider}")
    if provider == "ninguno":
        return (("Sin modelo externo seleccionado: solo respuestas deterministas "
                 "(guardas, informe, calendario) y Ollama para busqueda. "
                 "Puedes activar un proveedor de pago cuando quieras."),
                f"Modelo que piensa: {_modelo_actual_texto()}")
    return ((f"Proveedor principal de operativa: **{provider}**. "
             "La cadena lo intentara primero y saltara al siguiente si no hay clave o falla. "
             "El cambio aplica al instante, sin reiniciar."),
            f"Modelo que piensa: {_modelo_actual_texto()}")


def _leer_claves_locales() -> dict[str, str]:
    from llm.router import KEYS_FILE
    out: dict[str, str] = {}
    try:
        if KEYS_FILE.is_file():
            for line in KEYS_FILE.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    out[k.strip()] = v.strip()
    except Exception:
        pass
    return out


def _escribir_claves_locales(claves: dict[str, str]) -> None:
    from llm.router import KEYS_FILE
    KEYS_FILE.parent.mkdir(parents=True, exist_ok=True)
    texto = "# Claves API locales de Socrates Financial IA. NO compartir este archivo.\n" + "".join(
        f"{k}={v}\n" for k, v in claves.items() if v
    )
    KEYS_FILE.write_text(texto, encoding="utf-8")


def _guardar_clave(provider: str, clave: str) -> str:
    import os
    if not provider or provider == "ninguno":
        return "Primero elige arriba un proveedor (Gemini, Groq u OpenRouter)."
    if not clave or not clave.strip():
        return "Escribe la clave en el campo antes de guardar."
    env_name = (models_config().get("_defaults", {}) or {}).get(provider, {}).get("api_key_env")
    if not env_name:
        return f"El proveedor {provider} no tiene variable de clave configurada."
    claves = _leer_claves_locales()
    claves[env_name] = clave.strip()
    _escribir_claves_locales(claves)
    os.environ[env_name] = clave.strip()
    log_event("principal", "clave_guardada",
              f"Clave guardada desde la interfaz para {provider} (variable {env_name}); el valor no se registra")
    return (f"Clave guardada para **{provider}** en este equipo (archivo local privado). "
            "Ya puedes usarlo: elige ese proveedor arriba y pulsa «Aplicar».")


def _borrar_clave(provider: str) -> str:
    import os
    env_name = (models_config().get("_defaults", {}) or {}).get(provider, {}).get("api_key_env")
    if not env_name:
        return "Elige primero un proveedor."
    claves = _leer_claves_locales()
    claves.pop(env_name, None)
    _escribir_claves_locales(claves)
    os.environ.pop(env_name, None)
    log_event("principal", "clave_borrada",
              f"Clave borrada desde la interfaz para {provider} (variable {env_name})")
    return f"Clave de **{provider}** borrada de este equipo."


EVENTOS_HEADERS = ["Fecha", "Agente", "Tipo", "Severidad", "Simbolo", "Mensaje"]


def _eventos_df():
    rows = [
        [
            e["ts"][:19].replace("T", " "),
            e["agent"],
            e["kind"],
            e["severity"],
            e.get("symbol") or "",
            e["message"],
        ]
        for e in reversed(get_events(limit=150))
    ]
    return rows or [["-", "-", "-", "-", "-", "Sin eventos"]]


def build_app() -> gr.Blocks:
    cfg = settings()
    snap = get_snapshot()
    guarda_inicial = format_resultado(snap, evaluate(snap))
    inicial = build_report(mark_seen=False)

    with gr.Blocks(title="Socrates Financial IA") as app:
        gr.Markdown(
            "# Socrates Financial IA  -  MODO DEMO\n"
            "Sistema multiagente con calendario operativo. Ningun agente envia ordenes todavia."
        )

        with gr.Accordion("Informe de actividad desde tu ultima visita", open=True):
            informe_box = gr.Textbox(value=inicial, lines=8, show_label=False, interactive=False)
            gr.Button("Actualizar informe").click(_informe, outputs=informe_box)

        with gr.Tabs():
            # Primera pestana: chat con el Principal. La segunda es Modelos,
            # siempre visible sin abrir el menu de pestanas ocultas.
            with gr.Tab("Principal"):
                gr.Markdown("**principal** · estado: `activo`  \n"
                            "Enruta la conversacion al agente correspondiente. "
                            "Prueba: *«revisa el margen»* o *«que agentes tienes»*.")
                modelo_box = gr.Textbox(
                    value=f"Modelo que piensa: {_modelo_actual_texto()}",
                    lines=2, show_label=False, interactive=False)
                chatbot = gr.Chatbot(height=380, label="Chat con el Principal")
                hilos = get_messages("principal", 50)
                if hilos:
                    chatbot.value = [_msg(m["role"], m["content"]) for m in hilos]
                txt = gr.Textbox(placeholder="Escribe tu mensaje y pulsa Enter...", label="Mensaje")
                txt.submit(_responder, inputs=[txt, chatbot], outputs=[txt, chatbot])
                gr.Button("Enviar").click(_responder, inputs=[txt, chatbot], outputs=[txt, chatbot])
                gr.Button("Limpiar conversacion").click(_limpiar_chat, outputs=chatbot)

            with gr.Tab("Modelos"):
                gr.Markdown(
                    "### Modelos por tarea\n"
                    "Aqui se elige el proveedor. La **clave** nunca se escribe en la app: "
                    "se lee de la variable de entorno indicada (ver columna Clave: si/no).\n"
                    "- **busqueda** = Ollama local, solo leer/extraer datos.\n"
                    "- **razonamiento** = operativa diaria, modelo pequeno y barato, con cadena de respaldo.\n"
                    "- **creacion** = modelo grande, solo para crear archivos y herramientas."
                )
                gr.Dataframe(value=_modelos_rows(), headers=MODELOS_HEADERS,
                             interactive=False, wrap=True)
                _labels = {
                    "ninguno": "Ninguno por ahora (solo determinista + Ollama busqueda)",
                    "google": "Google AI Studio / Gemini - GRATIS con limite",
                    "groq": "Groq - GRATIS con limite",
                    "openrouter": "OpenRouter (:free) - GRATIS con limite",
                    "openai": "OpenAI (gpt-4o-mini) - de pago",
                    "anthropic": "Anthropic (claude-3-5-haiku) - de pago",
                    "muse": "Muse (pasarela personalizable)",
                    "custom": "Personalizado (OpenAI-compatible)",
                }
                _defaults = models_config().get("_defaults", {}) or {}
                _choices = [(_labels.get(k, k), k) for k in _labels if k == "ninguno" or k in _defaults]
                _actual = _proveedor_actual()
                proveedor_dd = gr.Dropdown(
                    choices=_choices,
                    value=_actual if _actual in [v for _, v in _choices] else "ninguno",
                    label="Proveedor principal de operativa",
                )
                gr.Markdown(
                    "_Notas: **AI Studio** es donde se obtiene la clave de Gemini (mismo backend). "
                    "**Muse** y **Personalizado** quedan como huecos OpenAI-compatibles: hay que "
                    "rellenar `base_url`, modelo y clave en `config/models.yaml`. "
                    "**Arena** es chat web de consumo sin API publica comparable; si ofrece endpoint, "
                    "entraria por el hueco Personalizado._"
                )
                pref_out = gr.Textbox(lines=2, show_label=False, interactive=False,
                                      placeholder="Aun no has cambiado el proveedor en esta sesion.")
                gr.Button("Aplicar proveedor principal").click(
                    _aplicar_preferencia, inputs=proveedor_dd, outputs=[pref_out, modelo_box])
                gr.Markdown(
                    "### Clave API (se pega aqui, no en Anaconda)\n"
                    "Elige el proveedor arriba, pega su clave y pulsa **Guardar clave**. "
                    "Se guarda en un archivo local privado de este proyecto "
                    "(`config/api_keys.env`): no se muestra, no se envia a ningun sitio salvo "
                    "al propio proveedor al hacer la llamada, y no debes compartir ese archivo. "
                    "Al guardar, elige de nuevo el proveedor y pulsa **Aplicar**."
                )
                clave_box = gr.Textbox(type="password", label="Clave API del proveedor elegido",
                                       placeholder="Pega aqui la clave...")
                with gr.Row():
                    gr.Button("Guardar clave").click(
                        _guardar_clave, inputs=[proveedor_dd, clave_box], outputs=pref_out)
                    gr.Button("Borrar clave").click(
                        _borrar_clave, inputs=proveedor_dd, outputs=pref_out)

            for ag in agents_config():
                if ag["id"] == "principal":
                    continue
                with gr.Tab(ag["titulo"]):
                    gr.Markdown(f"**{ag['id']}** · estado: `{ag['estado']}`  \n{ag['rol']}")
                    if ag["estado"] != "activo":
                        gr.Markdown(
                            f"_{ag.get('descripcion', '')}_\n\n"
                            f"Permisos previstos: `{', '.join(ag.get('permisos', []))}`. "
                            "Pendiente de definir contigo: fuentes, reglas y modelo."
                        )
                        continue

                    if ag["id"] == "vigilante":
                        gr.Markdown(
                            f"Snapshot actual: **{snap.get('modo')}** - "
                            f"Margin Level **{snap.get('margin_level_pct')}%** - "
                            f"margen libre **{snap.get('margin_free')}**"
                        )
                        salida = gr.Textbox(value=guarda_inicial, lines=10,
                                            show_label=False, interactive=False)
                        gr.Button("Ejecutar guarda diaria").click(_guarda, outputs=salida)

            # Analistas por empresa/industria: uno por entrada de config/universe.yaml,
            # ninguno impuesto. Sin entradas, una sola pestana explicativa.
            _universo = universe_config()
            _analistas = (
                [("empresa", e) for e in (_universo.get("empresas") or [])]
                + [("industria", e) for e in (_universo.get("industrias") or [])]
            )
            if not _analistas:
                with gr.Tab("Analistas"):
                    gr.Markdown(
                        "### Analistas por empresa e industria\n"
                        "Cada empresa y cada industria que definas tendra **su propia pestana** "
                        "y su propio expediente (`memory/analysts/<id>/`), sin mezclarse con las demas.\n\n"
                        "Todavia no hay ninguno definido: se iran creando contigo desde "
                        "`config/universe.yaml` (p. ej. una empresa con su simbolo MT5 y rol "
                        "operable/vigilada, o una industria como la de salud). "
                        "Ninguno viene impuesto por defecto."
                    )
            for _tipo, _ent in _analistas:
                _titulo = _ent.get("nombre") or _ent.get("id", "?")
                with gr.Tab(f"{_tipo}: {_titulo}"):
                    gr.Markdown(
                        f"**Analista de {_tipo}** · `{_ent.get('id', '?')}` · "
                        f"rol: `{_ent.get('rol', 'vigilada')}`  \n"
                        f"Simbolo MT5: `{_ent.get('simbolo_mt5', '-')}`  \n"
                        f"Expediente propio: `memory/analysts/{_ent.get('id', '?')}/`  \n"
                        "Estado: pendiente de definir fuentes, reglas y modelo contigo."
                    )

            with gr.Tab("Calendario"):
                playbook = (ROOT / "memory" / "playbook.md").read_text(encoding="utf-8")
                gr.Markdown("### Calendario operativo y preguntas bajo demanda\n" + playbook)

            with gr.Tab("Actividad"):
                gr.Dataframe(value=_eventos_df(), headers=EVENTOS_HEADERS,
                             interactive=False, wrap=True)

            with gr.Tab("Herramientas"):
                gr.Dataframe(
                    value=[
                        [t["nombre"], ", ".join(t["permisos"]), t["descripcion"]]
                        for t in list_tools()
                    ],
                    headers=["Nombre", "Permisos", "Descripcion"],
                    interactive=False,
                    wrap=True,
                )

        if cfg.get("ui", {}).get("informe_por_defecto", True):
            app.load(_informe, outputs=informe_box)

    return app


if __name__ == "__main__":
    ui_cfg = settings().get("ui", {})
    build_app().launch(
        server_name=ui_cfg.get("host", "127.0.0.1"),
        server_port=int(ui_cfg.get("port", 7860)),
        theme=gr.themes.Soft(),
        inbrowser=False,
    )
