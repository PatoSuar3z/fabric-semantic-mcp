"""Azure authentication. Delegated only - the tool acts as the signed-in user,
so Row Level Security in the semantic model always applies."""
from __future__ import annotations

import json
import shutil
import subprocess  # noqa: S404 - only ever invokes the Azure CLI on a resolved path
import time

RESOURCE = "https://analysis.windows.net/powerbi/api"

_cache: dict = {"token": None, "expires": 0.0}

SETUP_STEPS = """No hay una sesion de Azure activa.

Paso 1 - Instalar Azure CLI (si no la tenes):
  macOS    : brew install azure-cli
  Windows  : winget install Microsoft.AzureCLI
  Linux    : curl -sL https://aka.ms/InstallAzureCLIDeb | sudo bash

Paso 2 - Iniciar sesion (se abre el navegador):
  az login

Paso 3 - Si pertenecen a varios tenants, elegir el correcto:
  az login --tenant <dominio-de-tu-organizacion>

Paso 4 - Volver aca y pedir de nuevo la conexion.

No se necesita registrar ninguna aplicacion ni pedirle permisos a TI:
se reutiliza la sesion de Azure CLI que ya existe en tu equipo."""


class AuthError(RuntimeError):
    """Raised when no usable Azure session is available."""


def _az() -> str:
    path = shutil.which("az")
    if not path:
        raise AuthError(
            "Azure CLI ('az') no esta instalada.\n\n" + SETUP_STEPS
        )
    return path


def account() -> dict:
    """Return the signed-in account, or raise AuthError with guidance."""
    try:
        out = subprocess.run(  # noqa: S603
            [_az(), "account", "show", "-o", "json"],
            capture_output=True, text=True, timeout=30, check=False,
        )
    except subprocess.TimeoutExpired as err:
        raise AuthError(
            "Azure CLI no respondio a tiempo. Proba correr 'az account show'."
        ) from err
    if out.returncode != 0:
        raise AuthError(SETUP_STEPS)
    return json.loads(out.stdout)


def token() -> str:
    """Access token for the Power BI / Fabric APIs, cached until shortly before expiry."""
    if _cache["token"] and time.time() < _cache["expires"] - 120:
        return _cache["token"]
    out = subprocess.run(  # noqa: S603
        [_az(), "account", "get-access-token", "--resource", RESOURCE, "-o", "json"],
        capture_output=True, text=True, timeout=60, check=False,
    )
    if out.returncode != 0:
        raise AuthError(SETUP_STEPS)
    data = json.loads(out.stdout)
    _cache["token"] = data["accessToken"]
    _cache["expires"] = time.time() + int(data.get("expires_in", 3300))
    return _cache["token"]
