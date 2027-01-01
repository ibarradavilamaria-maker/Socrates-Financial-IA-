"""Enrutador de modelos por agente: local (Ollama), API configurable o determinista.

Las claves nunca se guardan en archivos del proyecto: se leen de variables de entorno
cuyo nombre se declara en config/models.yaml.
"""
from __future__ import annotations

import os
from typing import Any

import requests

from core.config import ROOT, models_config
from llm.base import LLMResponse, Provider

KEYS_FILE = ROOT / "config" / "api_keys.env"


def load_local_keys() -> None:
    """Carga las claves guardadas desde la interfaz (config/api_keys.env).

    Archivo local y privado del proyecto. No sobrescribe variables ya
    definidas en el entorno del sistema.
    """
    try:
        if not KEYS_FILE.is_file():
            return
        for line in KEYS_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            name, value = line.split("=", 1)
            os.environ.setdefault(name.strip(), value.strip())
    except Exception:
        pass


load_local_keys()


class DeterministicProvider(Provider):
    name = "deterministic"

    def chat(self, system: str, user: str) -> LLMResponse:
        return LLMResponse(
            ok=False,
            text="",
            provider=self.name,
            model=self.model,
            error="Este agente no usa modelo de lenguaje; trabaja con reglas deterministas.",
        )


class OllamaProvider(Provider):
    name = "ollama"

    def __init__(self, model: str, url: str, timeout: int = 10, num_predict: int = 200):
        super().__init__(model)
        self.url = url
        self.timeout = timeout
        self.num_predict = num_predict

    def chat(self, system: str, user: str) -> LLMResponse:
        payload = {
            "model": self.model,
            "stream": False,
            "options": {"temperature": 0.2, "num_predict": self.num_predict},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        try:
            r = requests.post(self.url, json=payload, timeout=self.timeout)
            r.raise_for_status()
            content = r.json()["message"]["content"]
            return LLMResponse(True, content.strip(), self.name, self.model)
        except Exception as exc:
            return LLMResponse(False, "", self.name, self.model, f"Ollama no disponible: {exc}")


class OpenAICompatProvider(Provider):
    """Sirve para OpenAI, Google (endpoint compatible) y cualquier API OpenAI-like."""

    name = "api"

    def __init__(self, model: str, base_url: str, api_key_env: str, timeout: int = 60):
        super().__init__(model)
        self.base_url = base_url
        self.api_key_env = api_key_env
        self.timeout = timeout

    def chat(self, system: str, user: str) -> LLMResponse:
        key = os.environ.get(self.api_key_env)
        if not key:
            return LLMResponse(
                False, "", self.name, self.model,
                f"Falta la variable de entorno {self.api_key_env} (no configurada).",
            )
        payload = {
            "model": self.model,
            "max_tokens": 700,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        try:
            r = requests.post(
                self.base_url,
                json=payload,
                headers={"Authorization": f"Bearer {key}"},
                timeout=self.timeout,
            )
            r.raise_for_status()
            data = r.json()
            content = data["choices"][0]["message"]["content"]
            return LLMResponse(True, content.strip(), self.name, self.model)
        except Exception as exc:
            return LLMResponse(False, "", self.name, self.model, f"API no disponible: {exc}")


class AnthropicProvider(Provider):
    name = "api"

    def __init__(self, model: str, base_url: str, api_key_env: str, timeout: int = 60):
        super().__init__(model)
        self.base_url = base_url
        self.api_key_env = api_key_env
        self.timeout = timeout

    def chat(self, system: str, user: str) -> LLMResponse:
        key = os.environ.get(self.api_key_env)
        if not key:
            return LLMResponse(
                False, "", self.name, self.model,
                f"Falta la variable de entorno {self.api_key_env} (no configurada).",
            )
        payload = {
            "model": self.model,
            "max_tokens": 1024,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }
        try:
            r = requests.post(
                self.base_url,
                json=payload,
                headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                timeout=self.timeout,
            )
            r.raise_for_status()
            content = r.json()["content"][0]["text"]
            return LLMResponse(True, content.strip(), self.name, self.model)
        except Exception as exc:
            return LLMResponse(False, "", self.name, self.model, f"API no disponible: {exc}")


def _build(provider_name: str, cfg: dict[str, Any], defaults: dict[str, Any]) -> Provider:
    model = cfg.get("model", "")
    if provider_name == "deterministic":
        return DeterministicProvider("deterministic")
    if provider_name == "ollama":
        d = defaults.get("ollama", {})
        return OllamaProvider(
            model or d.get("model", "llama3.2"),
            cfg.get("url", d.get("url", "http://localhost:11434/api/chat")),
            int(cfg.get("timeout", d.get("timeout", 20))),
            int(cfg.get("num_predict", d.get("num_predict", 200))),
        )
    if provider_name == "anthropic":
        d = defaults.get("anthropic", {})
        prov = AnthropicProvider(
            model or d.get("model", ""),
            cfg.get("base_url", d.get("base_url", "")),
            cfg.get("api_key_env", d.get("api_key_env", "ANTHROPIC_API_KEY")),
            int(cfg.get("timeout", d.get("timeout", 60))),
        )
        prov.name = provider_name
        return prov
    if provider_name in ("openai", "google") or provider_name in defaults:
        # Incluye huecos personalizables (muse, custom, ...) compatibles con OpenAI
        d = defaults.get(provider_name, {})
        prov = OpenAICompatProvider(
            model or d.get("model", ""),
            cfg.get("base_url", d.get("base_url", "")),
            cfg.get("api_key_env", d.get("api_key_env", "")),
            int(cfg.get("timeout", d.get("timeout", 60))),
        )
        prov.name = provider_name
        return prov
    return DeterministicProvider("desconocido")


def get_provider_for_profile(profile_name: str) -> Provider:
    """Devuelve el proveedor de un perfil (busqueda | razonamiento)."""
    cfg = models_config()
    perfil = cfg.get("perfiles", {}).get(profile_name, {})
    return _build(perfil.get("provider", "deterministic"), perfil, cfg.get("_defaults", {}))


def get_provider(agent_id: str) -> Provider:
    cfg = models_config()
    defaults = cfg.get("_defaults", {})
    entry = dict(cfg.get("agents", {}).get(agent_id, {}))
    if "perfil" in entry:
        perfil = cfg.get("perfiles", {}).get(entry["perfil"], {})
        entry = {**perfil, **entry}
    return _build(entry.get("provider", "deterministic"), entry, defaults)


def chat(agent_id: str, system: str, user: str) -> LLMResponse:
    return get_provider(agent_id).chat(system, user)


def chat_busqueda(system: str, user: str) -> LLMResponse:
    """Solo busqueda/extraccion acotada con Ollama local. No razonar."""
    return get_provider_for_profile("busqueda").chat(system, user)


def _cadena_ordenada(cadena: list) -> list:
    """La cadena solo se activa si el usuario eligio un proveedor en la interfaz.

    Sin eleccion (o con 'ninguno') no se usa ningun modelo externo: el sistema
    responde con lo determinista y Ollama queda solo para busqueda.
    """
    try:
        from core.config import load_yaml
        pref = load_yaml("config/model_preference.yaml")
        principal = (pref or {}).get("principal") if isinstance(pref, dict) else None
    except Exception:
        principal = None
    if not principal or principal == "ninguno":
        return []
    if principal:
        if any(e.get("provider") == principal for e in cadena):
            cadena = sorted(cadena, key=lambda e: 0 if e.get("provider") == principal else 1)
        else:
            # Proveedor elegido fuera de la cadena (p. ej. muse/custom): entra primero
            from core.config import models_config as _mc
            d = (_mc().get("_defaults", {}) or {}).get(principal)
            if d:
                entrada = {k: d[k] for k in ("base_url", "model", "api_key_env", "timeout") if k in d}
                entrada["provider"] = principal
                cadena = [entrada] + cadena
    return cadena


def chat_razonamiento(system: str, user: str) -> LLMResponse:
    """Razonamiento con cadena de respaldo: openai -> anthropic -> google.

    Los proveedores sin clave configurada se saltan al instante. Coste habitual:
    pregunta operativa corta = fraccion de centavo en cualquier eslabon.
    El orden lo manda config/model_preference.yaml si el usuario eligio uno en la interfaz.
    """
    cfg = models_config()
    cadena = _cadena_ordenada(list(cfg.get("cadena_razonamiento") or []))
    if not cadena:
        return LLMResponse(
            False, "", "api", "ninguno",
            "Ningun proveedor de razonamiento seleccionado (arranque sin modelo externo). "
            "Elige uno en la pestana Modelos cuando quieras activar un modelo de pago.",
        )
    errores: list[str] = []
    for entry in cadena:
        prov = _build(entry.get("provider", "deterministic"), entry, cfg.get("_defaults", {}))
        system_i = (
            f"{system}\nProveedor que te ejecuta: {entry.get('provider')}; "
            f"modelo: {entry.get('model')}. Si te preguntan que modelo o proveedor eres, "
            "responde exactamente eso, sin inventar."
        )
        resp = prov.chat(system_i, user)
        if resp.ok:
            return resp
        errores.append(f"{entry.get('provider')}/{entry.get('model')}: {resp.error}")
    ultimo = cadena[-1] if cadena else {}
    return LLMResponse(
        False, "", "api", str(ultimo.get("model", "sin proveedor")),
        "Ningun proveedor de razonamiento disponible -> " + " | ".join(errores),
    )
