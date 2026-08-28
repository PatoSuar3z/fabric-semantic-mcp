"""Clients for the two APIs this tool needs.

Fabric API   (api.fabric.microsoft.com) -> discover workspaces, items, model definitions
Power BI API (api.powerbi.com)          -> execute DAX

Every call here is read-only. No endpoint in this module can create, modify or
delete anything in the tenant.
"""
from __future__ import annotations

import base64
import re
import time

import httpx

from .auth import token

FABRIC = "https://api.fabric.microsoft.com/v1"
POWERBI = "https://api.powerbi.com/v1.0/myorg"
TIMEOUT = 120.0


class FabricError(RuntimeError):
    pass


def _headers() -> dict:
    return {"Authorization": f"Bearer {token()}"}


def _get(url: str) -> dict:
    r = httpx.get(url, headers=_headers(), timeout=TIMEOUT)
    if r.status_code == 403:
        raise FabricError(
            "Acceso denegado (403). Tu cuenta no tiene permiso sobre ese recurso, "
            "o el tenant restringe el uso de APIs. Pedile a tu admin de Fabric "
            "acceso de lectura al area de trabajo."
        )
    if r.status_code >= 400:
        raise FabricError(f"HTTP {r.status_code}: {r.text[:300]}")
    return r.json()


def list_workspaces() -> list[dict]:
    items = _get(f"{FABRIC}/workspaces").get("value", [])
    return sorted(items, key=lambda w: (w.get("displayName") or "").lower())


def list_semantic_models(workspace_id: str) -> list[dict]:
    url = f"{FABRIC}/workspaces/{workspace_id}/items?type=SemanticModel"
    items = _get(url).get("value", [])
    return sorted(items, key=lambda i: (i.get("displayName") or "").lower())


def get_definition(workspace_id: str, model_id: str) -> dict[str, str]:
    """Fetch the model's TMDL definition. Long-running: returns 202 then polls.

    Returns a mapping of part path -> decoded text.
    """
    url = f"{FABRIC}/workspaces/{workspace_id}/semanticModels/{model_id}/getDefinition"
    r = httpx.post(url, headers={**_headers(), "Content-Length": "0"}, timeout=TIMEOUT)

    if r.status_code == 200:
        payload = r.json()
    elif r.status_code == 202:
        location = r.headers.get("Location")
        if not location:
            raise FabricError("La API acepto la operacion pero no devolvio una URL de seguimiento.")
        payload = _poll(location)
    else:
        raise FabricError(f"HTTP {r.status_code}: {r.text[:300]}")

    parts = payload.get("definition", {}).get("parts", [])
    out: dict[str, str] = {}
    for p in parts:
        try:
            out[p["path"]] = base64.b64decode(p["payload"]).decode("utf-8", errors="replace")
        except (KeyError, ValueError, TypeError):
            # A part we cannot decode is skipped; the rest of the model is still usable.
            continue
    if not out:
        raise FabricError("La definicion del modelo vino vacia.")
    return out


def _poll(location: str, attempts: int = 40, delay: float = 2.0) -> dict:
    for _ in range(attempts):
        status = _get(location).get("status")
        if status == "Succeeded":
            return _get(f"{location.rstrip('/')}/result")
        if status == "Failed":
            raise FabricError("Fabric no pudo devolver la definicion del modelo.")
        time.sleep(delay)
    raise FabricError("Timeout esperando la definicion del modelo.")


# --- DAX execution -----------------------------------------------------------

_ALLOWED = re.compile(r"^\s*(evaluate|define)\b", re.IGNORECASE)


def _strip_comments(dax: str) -> str:
    dax = re.sub(r"/\*.*?\*/", " ", dax, flags=re.DOTALL)
    dax = re.sub(r"(^|\s)//[^\n]*", " ", dax)
    dax = re.sub(r"(^|\s)--[^\n]*", " ", dax)
    return dax.strip()


def validate_dax(dax: str) -> None:
    """Reject anything that is not a read-only DAX query.

    executeQueries is already read-only server-side; this is defence in depth so
    the tool cannot be talked into attempting a write by a crafted prompt.
    """
    body = _strip_comments(dax)
    if not body:
        raise FabricError("La consulta esta vacia.")
    if not _ALLOWED.match(body):
        raise FabricError(
            "Solo se permiten consultas de lectura: la consulta debe empezar con "
            "EVALUATE o DEFINE."
        )


def execute_dax(workspace_id: str, model_id: str, dax: str, impersonate: str | None = None) -> dict:
    validate_dax(dax)
    url = f"{POWERBI}/groups/{workspace_id}/datasets/{model_id}/executeQueries"
    body: dict = {
        "queries": [{"query": dax}],
        "serializerSettings": {"includeNulls": True},
    }
    if impersonate:
        body["impersonatedUserName"] = impersonate
    r = httpx.post(url, headers={**_headers(), "Content-Type": "application/json"},
                   json=body, timeout=TIMEOUT)
    data = r.json() if r.content else {}
    if r.status_code >= 400 or "error" in data:
        raise FabricError(_explain_dax_error(data, r.status_code, r.text))
    tables = data["results"][0].get("tables", [])
    return {"rows": tables[0].get("rows", []) if tables else []}


_DAX_HINTS = {
    "3239575574": (
        "El motor rechazo la consulta. Causa mas frecuente: se usaron funciones de "
        "metadata (INFO.TABLES, INFO.MEASURES, DMVs), que la API executeQueries no "
        "permite. Para inspeccionar el modelo usa get_model_schema, que lee el TMDL."
    ),
}


def _explain_dax_error(data: dict, status: int, raw: str) -> str:
    err = data.get("error", {})
    code = err.get("code", f"HTTP {status}")
    detail = ""
    for d in err.get("pbi.error", {}).get("details", []):
        value = str(d.get("detail", {}).get("value", ""))
        if value in _DAX_HINTS:
            detail = _DAX_HINTS[value]
            break
        if value and value != "Failed to execute the DAX query.":
            detail = value
    if not detail:
        detail = raw[:300]
    return f"{code}: {detail}"
