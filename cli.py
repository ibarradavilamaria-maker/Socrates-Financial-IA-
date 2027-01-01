"""Interfaz de terminal de Socrates Financial IA.

Ejemplos:
  python -m ui.cli status
  python -m ui.cli vigilar
  python -m ui.cli informe
  python -m ui.cli agentes
  python -m ui.cli chat -m "revisa el margen"
  python -m ui.cli chat
"""
from __future__ import annotations

import argparse

from agents.principal import PrincipalAgent
from agents.vigilante import run_guard
from core.config import agents_config, settings
from core.report import build_report
from tools.account import get_snapshot
from tools.registry import list_tools


def main() -> None:
    ap = argparse.ArgumentParser(description="Socrates Financial IA (modo demo)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", help="estado de la cuenta y modo de operacion")
    sub.add_parser("vigilar", help="ejecutar la guarda diaria del Vigilante")
    sub.add_parser("informe", help="informe de lo ocurrido desde la ultima visita")
    sub.add_parser("agentes", help="agentes declarados y herramientas")
    p_chat = sub.add_parser("chat", help="chatear con el Principal")
    p_chat.add_argument("-m", "--mensaje", help="un solo mensaje y salir")
    args = ap.parse_args()

    print(f"Modo: {settings().get('mode', 'demo').upper()} (sin envio de ordenes)\n")

    if args.cmd == "status":
        snap = get_snapshot()
        for k in ("modo", "account_source", "balance", "equity", "profit", "margin",
                  "margin_free", "margin_level_pct", "nota"):
            print(f"  {k}: {snap.get(k)}")
        print(f"  posiciones: {len(snap.get('positions') or [])}")
    elif args.cmd == "vigilar":
        print(run_guard()["texto"])
    elif args.cmd == "informe":
        print(build_report(mark_seen=True))
    elif args.cmd == "agentes":
        print("AGENTES")
        for a in agents_config():
            print(f"  [{a['estado']:9}] {a['id']:18} {a['rol']}")
        print("\nHERRAMIENTAS")
        for t in list_tools():
            print(f"  {t['nombre']:18} {','.join(t['permisos']):20} {t['descripcion']}")
    elif args.cmd == "chat":
        agente = PrincipalAgent()
        if args.mensaje:
            print(agente.respond(args.mensaje))
            return
        print("Escribe 'salir' para terminar.")
        while True:
            try:
                msg = input("tu> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not msg or msg.lower() in ("salir", "exit", "quit"):
                break
            print(agente.respond(msg))
            print()


if __name__ == "__main__":
    main()
