#!/usr/bin/env python3
"""Deploy the demo semantic model into a Fabric workspace.

This script WRITES to your tenant: it creates one Semantic Model item. It is not
part of the MCP server, which remains read-only and cannot invoke it. Run it
yourself, against a workspace you are comfortable creating items in.

    python scripts/deploy_demo.py --list
    python scripts/deploy_demo.py --workspace "Mi Sandbox"
    python scripts/deploy_demo.py --workspace <id> --name "Demo Ventas" --yes
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from demo import build  # noqa: E402
from src.fabric_semantic_mcp.auth import AuthError, token  # noqa: E402

FABRIC = "https://api.fabric.microsoft.com/v1"


def _headers() -> dict:
    return {"Authorization": f"Bearer {token()}", "Content-Type": "application/json"}


def list_workspaces() -> list[dict]:
    r = httpx.get(f"{FABRIC}/workspaces", headers=_headers(), timeout=60)
    r.raise_for_status()
    return sorted(r.json().get("value", []), key=lambda w: (w.get("displayName") or "").lower())


def resolve(choice: str, workspaces: list[dict]) -> dict | None:
    for w in workspaces:
        if w["id"] == choice or (w.get("displayName") or "").lower() == choice.lower():
            return w
    matches = [w for w in workspaces
               if choice.lower() in (w.get("displayName") or "").lower()]
    return matches[0] if len(matches) == 1 else None


def create(workspace_id: str, name: str) -> str:
    r = httpx.post(f"{FABRIC}/workspaces/{workspace_id}/items",
                   headers=_headers(), json=build.payload(name), timeout=180)
    if r.status_code in (200, 201):
        return r.json().get("id", "creado")
    if r.status_code == 202:
        location = r.headers.get("Location")
        for _ in range(60):
            status = httpx.get(location, headers=_headers(), timeout=60).json()
            if status.get("status") == "Succeeded":
                result = httpx.get(f"{location.rstrip('/')}/result",
                                   headers=_headers(), timeout=60)
                return result.json().get("id", "creado")
            if status.get("status") == "Failed":
                raise SystemExit(f"Fabric rechazo la creacion: {status}")
            time.sleep(3)
        raise SystemExit("Timeout esperando la creacion del modelo.")
    raise SystemExit(f"HTTP {r.status_code}: {r.text[:400]}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workspace", help="nombre o ID del area de trabajo destino")
    ap.add_argument("--name", default="Demo Ventas", help="nombre del modelo a crear")
    ap.add_argument("--list", action="store_true", help="listar areas de trabajo y salir")
    ap.add_argument("--yes", action="store_true", help="no pedir confirmacion")
    args = ap.parse_args()

    try:
        workspaces = list_workspaces()
    except AuthError as e:
        raise SystemExit(str(e)) from e

    if args.list or not args.workspace:
        print("Areas de trabajo disponibles:\n")
        for w in workspaces:
            print(f"  {w['id']}  {w.get('displayName')}")
        if not args.workspace:
            print("\nVolve a correr el script con --workspace <nombre o id>")
        return

    target = resolve(args.workspace, workspaces)
    if not target:
        raise SystemExit(f"No pude identificar el area de trabajo '{args.workspace}'. "
                         "Corre con --list para verlas.")

    print(f"Se va a CREAR el modelo semantico '{args.name}'")
    print(f"en el area de trabajo '{target['displayName']}' ({target['id']}).")
    print("Esta operacion escribe en tu tenant.")
    if not args.yes and input("\nConfirmas? [s/N] ").strip().lower() not in ("s", "si", "y"):
        print("Cancelado.")
        return

    item_id = create(target["id"], args.name)
    print(f"\nListo. Modelo creado con ID {item_id}")
    print("Puede tardar un momento en cargar sus datos por primera vez.")
    print("Ahora pedile a Claude que se conecte a Fabric y elegi este modelo.")


if __name__ == "__main__":
    main()
