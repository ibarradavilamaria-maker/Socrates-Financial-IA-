# Socrates Financial IA

Sistema multiagente con **calendario operativo** y especialistas por empresa.
Arranca en **MODO DEMO**: ningun agente envia ordenes.

## Arranque

Doble clic en **`abrir_socrates.bat`** (Anaconda Prompt / cmd), o desde la terminal:

```cmd
cd /d "C:\Users\socra\Socrates_IA\Socrates Financial IA"
"C:\Users\socra\anaconda3\envs\Socrates_IA\python.exe" -m ui.web
```
Usa el entorno Conda `Socrates_IA` (Python 3.11, ya tiene todas las dependencias).
Abre `http://127.0.0.1:7860`. Al abrir la app se muestra el **informe de lo ocurrido
desde la ultima visita**, generado desde el registro de eventos (SQLite), no desde la
memoria de un modelo.

Interfaz de terminal:

```powershell
& 'C:\Users\socra\anaconda3\envs\Socrates_IA\python.exe' -m ui.cli status
& 'C:\Users\socra\anaconda3\envs\Socrates_IA\python.exe' -m ui.cli vigilar
& 'C:\Users\socra\anaconda3\envs\Socrates_IA\python.exe' -m ui.cli informe
& 'C:\Users\socra\anaconda3\envs\Socrates_IA\python.exe' -m ui.cli agentes
& 'C:\Users\socra\anaconda3\envs\Socrates_IA\python.exe' -m ui.cli chat
```

## Estructura

```
config/     settings.yaml, models.yaml, agents.yaml, risk_limits.yaml
core/       config, state (SQLite), report (informe)
llm/        router de modelos: ollama | openai | anthropic | google | deterministic
agents/     principal, vigilante (activos); especialista_ORCL, econometrico,
            portafolios, creador, ejecutor (declarados, pendientes)
tools/      registro de herramientas con permisos; snapshot de cuenta (solo lectura)
memory/     playbook.md (borrador vivo de tu lógica), lessons.jsonl
data/       socrates.sqlite (se crea al arrancar), fixture DEMO sintético
ui/         cli.py, web.py (Gradio, una pestaña por agente)
```

## Estado actual

- **Activos**: Principal (chat con enrutamiento) y Vigilante (guardas diarias de margen).
- **Guarda 1**: Margin Level >= 150% (`risk_limits.yaml`).
- **Guarda 2**: margen libre suficiente para cortos de cobertura sin caer por debajo de 140%.
  El calculo de cobertura es **PROVISIONAL** (usa el margen medio por lote como proxy)
  hasta definir contratos, nocional y tarifas reales del broker.
- **Pendientes de definir contigo**: PRD, fuentes de cuenta/precios/velas, criterio de
  «mejor desempeño», método de probabilidades, portafolios Michaud/elípticos y umbrales
  de RSI/medias. Estan recogidos en `memory/playbook.md`.

## Modelos y claves

Regla del operador: **Ollama local solo para busqueda/extraccion acotada; el razonamiento
y las respuestas abiertas van a un modelo externo configurable**.

En `config/models.yaml` hay dos perfiles:
- `busqueda` -> `ollama` / `qwen2.5:0.5b` (lectura y extraccion, no razona).
- `razonamiento` -> `openai` / `gpt-4o-mini` (por defecto; tambien `anthropic` o `google`).

Las claves se leen de variables de entorno (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`,
`GEMINI_API_KEY`); nunca se guardan en el proyecto. Sin clave, el Principal no intenta
usar el modelo local para pensar: lo dice con claridad y responde con las funciones
deterministas (guardas, agentes, herramientas, calendario e informe).

## Datos de cuenta

`config/settings.yaml` -> `account_source: demo` usa `data/demo_account.json`
(datos sinteticos, NO reales). Para leer MT5 en solo lectura, cambiar a `mt5`
(solo si la terminal MT5 esta abierta); si falla, cae a DEMO y lo registra como evento.
