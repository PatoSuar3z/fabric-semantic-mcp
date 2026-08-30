"""MCP server: ask business questions to Microsoft Fabric semantic models.

Read-only by construction. The server can list workspaces, read model metadata
and run DAX SELECT-style queries. It exposes no endpoint that can create,
modify, refresh or delete anything in the tenant.

The setup flow is a state machine held in ~/.fabric-semantic-mcp/session.json:
    login -> workspace -> model -> learn -> ready
Every tool reports where you are and what the next step is, so the assistant
never has to guess the order.
"""
from __future__ import annotations

import json
from typing import Any

try:  # MCP SDK 2.x
    from mcp.server.mcpserver import MCPServer
    from mcp.types import ToolAnnotations
except ImportError:  # MCP SDK 1.x
    from mcp.server.fastmcp import FastMCP as MCPServer  # type: ignore
    from mcp.types import ToolAnnotations

from . import fabric, state, tmdl
from .auth import AuthError, account

mcp = MCPServer(
    "fabric-semantic",
    instructions=(
        "Read-only access to Microsoft Fabric semantic models. Follow the setup "
        "flow in order (check_azure_login, list_workspaces, select_workspace, "
        "list_models, select_model, learn_model) before answering any business "
        "question. Never write DAX without first confirming names with "
        "get_model_schema or search_model, and literal values with resolve_values."
    ),
)

# Every tool in this server is read-only. Declaring it lets MCP clients show the
# user that this server cannot modify their tenant.
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=True)


def tool(fn):
    return mcp.tool(annotations=READ_ONLY)(fn)

MAX_ROWS = 500
PROFILE_CHUNK = 30
PROFILE_MAX_SAMPLED = 25
LOW_CARDINALITY = 50


# --- helpers -----------------------------------------------------------------

def _ref(table: str, column: str) -> str:
    return f"'{table}'[{column}]"


def _pick(items: list[dict], choice: str) -> dict | None:
    """Resolve a user choice: 1-based number, exact id, or (partial) name."""
    choice = (choice or "").strip()
    if not choice:
        return None
    if choice.isdigit():
        idx = int(choice) - 1
        return items[idx] if 0 <= idx < len(items) else None
    for it in items:
        if it.get("id") == choice:
            return it
    lowered = choice.lower()
    exact = [i for i in items if (i.get("displayName") or "").lower() == lowered]
    if exact:
        return exact[0]
    partial = [i for i in items if lowered in (i.get("displayName") or "").lower()]
    return partial[0] if len(partial) == 1 else None


def _numbered(items: list[dict]) -> str:
    return "\n".join(
        f"  {n}. {i.get('displayName')}" for n, i in enumerate(items, 1)
    )


def _need(step: str) -> str:
    return {
        "workspace": ("Todavia no elegiste un area de trabajo. "
                      "Usa list_workspaces y despues select_workspace."),
        "model": "Todavia no elegiste un modelo semantico. Usa list_models y despues select_model.",
        "learn": "El modelo esta elegido pero no analizado. Usa learn_model.",
    }[step]


def _session_or_error(require: str) -> tuple[dict | None, str | None]:
    s = state.load()
    if require in ("workspace", "model", "learn") and not s.get("workspace_id"):
        return None, _need("workspace")
    if require in ("model", "learn") and not s.get("model_id"):
        return None, _need("model")
    if require == "learn" and not state.read_card(s["model_id"]):
        return None, _need("learn")
    return s, None


# --- step 0: authentication --------------------------------------------------

@tool
def check_azure_login() -> str:
    """Step 0 of setup. Verify there is an active Azure session and show the
    user exactly how to sign in if there is not. Call this first, always."""
    try:
        acc = account()
    except AuthError as e:
        return f"PASO 0 - INICIAR SESION\n\n{e}"
    return (
        f"PASO 0 OK - sesion activa\n"
        f"  Usuario : {acc.get('user', {}).get('name')}\n"
        f"  Tenant  : {acc.get('tenantId')}\n"
        f"  Suscripcion: {acc.get('name')}\n\n"
        "Siguiente paso: list_workspaces, para ver tus areas de trabajo de Fabric."
    )


# --- step 1 & 2: workspace ---------------------------------------------------

@tool
def list_workspaces() -> str:
    """Step 1 of setup. List the Fabric workspaces the signed-in user can access.
    Show the numbered list to the user and let them choose one."""
    try:
        ws = fabric.list_workspaces()
    except (AuthError, fabric.FabricError) as e:
        return f"Error: {e}"
    if not ws:
        return ("No se encontraron areas de trabajo. Verifica que tu cuenta tenga "
                "acceso a Fabric y que estes en el tenant correcto (az login --tenant ...).")
    state.save(workspaces=[{"id": w["id"], "displayName": w.get("displayName")} for w in ws])
    return (
        f"PASO 1 - Tenes acceso a {len(ws)} areas de trabajo:\n\n{_numbered(ws)}\n\n"
        "Siguiente paso: select_workspace con el numero, el nombre o el ID."
    )


@tool
def select_workspace(choice: str) -> str:
    """Step 2 of setup. Choose the workspace to work in. Accepts the list number,
    the workspace name (full or partial) or its ID."""
    ws = state.load().get("workspaces")
    if not ws:
        try:
            ws = [{"id": w["id"], "displayName": w.get("displayName")}
                  for w in fabric.list_workspaces()]
        except (AuthError, fabric.FabricError) as e:
            return f"Error: {e}"
    picked = _pick(ws, choice)
    if not picked:
        return (f"No pude identificar '{choice}' entre tus areas de trabajo.\n\n"
                f"{_numbered(ws)}\n\nElegi por numero para evitar ambiguedades.")
    state.save(workspace_id=picked["id"], workspace_name=picked["displayName"],
               model_id=None, model_name=None)
    return (f"PASO 2 OK - area de trabajo: {picked['displayName']}\n\n"
            "Siguiente paso: list_models, para ver los modelos semanticos disponibles.")


# --- step 3 & 4: model -------------------------------------------------------

@tool
def list_models() -> str:
    """Step 3 of setup. List the semantic models in the selected workspace."""
    s, err = _session_or_error("workspace")
    if err:
        return err
    try:
        models = fabric.list_semantic_models(s["workspace_id"])
    except (AuthError, fabric.FabricError) as e:
        return f"Error: {e}"
    if not models:
        return (f"El area '{s['workspace_name']}' no tiene modelos semanticos, "
                "o no tenes permiso para verlos. Proba con otra area (select_workspace).")
    state.save(models=[{"id": m["id"], "displayName": m.get("displayName")} for m in models])
    return (
        f"PASO 3 - {len(models)} modelos semanticos en '{s['workspace_name']}':\n\n"
        f"{_numbered(models)}\n\n"
        "Siguiente paso: select_model con el numero, el nombre o el ID."
    )


@tool
def select_model(choice: str) -> str:
    """Step 4 of setup. Choose the semantic model to query. Accepts the list
    number, the model name (full or partial) or its ID."""
    s, err = _session_or_error("workspace")
    if err:
        return err
    models = s.get("models")
    if not models:
        try:
            models = [{"id": m["id"], "displayName": m.get("displayName")}
                      for m in fabric.list_semantic_models(s["workspace_id"])]
        except (AuthError, fabric.FabricError) as e:
            return f"Error: {e}"
    picked = _pick(models, choice)
    if not picked:
        return (f"No pude identificar '{choice}' entre los modelos.\n\n"
                f"{_numbered(models)}\n\nElegi por numero para evitar ambiguedades.")
    state.save(model_id=picked["id"], model_name=picked["displayName"])
    cached = state.read_card(picked["id"])
    nxt = ("Este modelo ya fue analizado antes. Podes preguntar directamente, "
           "o correr learn_model con refresh=true si el modelo cambio."
           if cached else
           "Siguiente paso: learn_model, para que el asistente estudie el modelo.")
    return f"PASO 4 OK - modelo: {picked['displayName']}\n\n{nxt}"


# --- step 5: learn -----------------------------------------------------------

@tool
def learn_model(refresh: bool = False, profile: bool = True) -> str:
    """Step 5 of setup. Read the model's full metadata (tables, columns, measures
    with their DAX, relationships) and profile its dimension columns so later
    questions can be answered without guessing. Result is cached on disk."""
    s, err = _session_or_error("model")
    if err:
        return err
    card = None if refresh else state.read_card(s["model_id"])
    if card is None:
        try:
            parts = fabric.get_definition(s["workspace_id"], s["model_id"])
        except (AuthError, fabric.FabricError) as e:
            return f"No pude leer la definicion del modelo: {e}"
        card = tmdl.build_card(
            parts,
            {"id": s["model_id"], "displayName": s.get("model_name")},
            {"id": s["workspace_id"], "displayName": s.get("workspace_name")},
        )
        if profile:
            card["profile"] = _profile(s["workspace_id"], s["model_id"], card)
            card["row_counts"] = _row_counts(s["workspace_id"], s["model_id"], card)
        state.write_card(s["model_id"], card)
    state.save(ready=True)
    return _summarize(card)


def _row_counts(workspace_id: str, model_id: str, card: dict) -> dict:
    """Row count per table. Size is the strongest hint about a table's role:
    the fact table is almost always orders of magnitude larger than its lookups."""
    counts: dict[str, int] = {}
    tables = [t["name"] for t in card["tables"]]
    for start in range(0, len(tables), PROFILE_CHUNK):
        chunk = tables[start:start + PROFILE_CHUNK]
        exprs = ", ".join(
            f'"t{start + n}", COUNTROWS(\'{name}\')' for n, name in enumerate(chunk)
        )
        try:
            res = fabric.execute_dax(workspace_id, model_id, f"EVALUATE ROW({exprs})")
        except fabric.FabricError:
            continue
        if not res["rows"]:
            continue
        row = res["rows"][0]
        for n, name in enumerate(chunk):
            value = row.get(f"[t{start + n}]")
            if isinstance(value, int):
                counts[name] = value
    return counts


def _profile(workspace_id: str, model_id: str, card: dict) -> dict:
    """Learn what the data actually looks like: distinct counts for text columns,
    and the real values of the low-cardinality ones. This is what stops the
    assistant from filtering on 'Norte' when the data says 'REGION NORTE'."""
    text_cols = [
        c for c in tmdl.columns(card)
        if (c.get("dataType") or "").lower() == "string"
    ]
    profile: dict[str, Any] = {}
    for start in range(0, len(text_cols), PROFILE_CHUNK):
        chunk = text_cols[start:start + PROFILE_CHUNK]
        exprs = ", ".join(
            f'"c{start + n}", DISTINCTCOUNT({_ref(c["table"], c["name"])})'
            for n, c in enumerate(chunk)
        )
        try:
            res = fabric.execute_dax(workspace_id, model_id, f"EVALUATE ROW({exprs})")
        except fabric.FabricError:
            continue
        if not res["rows"]:
            continue
        row = res["rows"][0]
        for n, c in enumerate(chunk):
            value = row.get(f"[c{start + n}]")
            if isinstance(value, int):
                profile[f'{c["table"]}[{c["name"]}]'] = {"distinct": value}

    sampled = 0
    for key, info in sorted(profile.items(), key=lambda kv: kv[1]["distinct"]):
        if sampled >= PROFILE_MAX_SAMPLED or not 0 < info["distinct"] <= LOW_CARDINALITY:
            continue
        table, column = key.split("[", 1)
        dax = f"EVALUATE TOPN({LOW_CARDINALITY}, VALUES({_ref(table, column[:-1])}))"
        try:
            res = fabric.execute_dax(workspace_id, model_id, dax)
        except fabric.FabricError:
            continue
        values = [str(next(iter(r.values()))) for r in res["rows"] if r]
        if values:
            info["values"] = values
            sampled += 1
    return profile


def _fmt(n) -> str:
    return f"{n:,}".replace(",", ".") if isinstance(n, int) else "?"


def _anatomy(card: dict) -> list[str]:
    """The part a person reads to understand how the model is built."""
    roles = tmdl.classify_tables(card)
    shape, meaning = tmdl.schema_shape(roles)
    counts = card.get("row_counts", {})

    lines = [f"ESQUEMA: {shape}", f"  {meaning}", ""]

    groups = [
        ("TABLAS DE HECHOS", "hecho", "Contienen los datos que se miden y suman."),
        ("DIMENSIONES", "dimension", "Aportan los cortes: por que columnas se puede agrupar."),
        ("DIMENSIONES DE FECHA", "dimension de fecha", "Habilitan los cortes por tiempo."),
        ("DIMENSIONES INTERMEDIAS", "dimension intermedia",
         "Cuelgan de otra dimension, no del hecho."),
        ("CONTENEDORES DE MEDIDAS", "contenedor de medidas", "Sin datos propios: agrupan medidas."),
        ("TABLAS DE PARAMETRO", "tabla de parametro",
         "Alimentan selectores, no se cruzan con el hecho."),
        ("TABLAS DESCONECTADAS", "desconectada", "Sin relaciones con el resto del modelo."),
    ]
    for title, role, blurb in groups:
        members = [r for r in roles if r["role"] == role]
        if not members:
            continue
        lines += [f"{title}  -  {blurb}"]
        for r in members:
            rows = f"{_fmt(counts.get(r['name']))} filas" if r["name"] in counts else "filas ?"
            detail = f"{r['columns']} columnas, {rows}"
            if r["measures"]:
                detail += f", {r['measures']} medidas"
            lines.append(f"  {r['name']}  ({detail})")
            if r["points_to"]:
                lines.append(f"     se conecta a: {', '.join(r['points_to'])}")
            elif r["referenced_by"]:
                lines.append(f"     la usan: {', '.join(r['referenced_by'])}")
        lines.append("")

    if card["relationships"]:
        lines += ["RELACIONES"]
        for rel in card["relationships"]:
            flag = "" if rel.get("active", True) else "   [inactiva]"
            both = "   [bidireccional]" if rel.get("crossFilter") == "bothDirections" else ""
            lines.append(f"  {rel['from']}  ->  {rel['to']}{flag}{both}")
        lines.append("")

    warnings = tmdl.model_warnings(card, roles)
    if warnings:
        lines += ["A TENER EN CUENTA"]
        lines += [f"  - {w}" for w in warnings]
        lines.append("")
    return lines


def _summarize(card: dict) -> str:
    ms = tmdl.measures(card)
    cols = tmdl.columns(card)
    counts = card.get("row_counts", {})
    lines = [
        "MODELO ANALIZADO. Ya podes hacer preguntas de negocio o de modelado.",
        "",
        f"Modelo        : {card['model']['name']}",
        f"Area          : {card['workspace']['name']}",
        f"Almacenamiento: {card['storage_mode']}",
        (f"Contenido     : {len(card['tables'])} tablas, {len(cols)} columnas, "
         f"{len(ms)} medidas, {len(card['relationships'])} relaciones"),
    ]
    if counts:
        lines.append(f"Volumen       : {_fmt(sum(counts.values()))} filas en total")
    lines += ["", "-" * 62, "COMO ESTA CONFORMADO EL MODELO", "-" * 62, ""]
    lines += _anatomy(card)

    lines += ["-" * 62, ""]
    if ms:
        lines += ["MEDIDAS DISPONIBLES"]
        for m in ms[:30]:
            desc = f" - {m['description']}" if m.get("description") else ""
            lines.append(f"  [{m['name']}]{desc}")
        if len(ms) > 30:
            lines.append(f"  ... y {len(ms) - 30} mas (usa search_model)")
    else:
        lines += ["Este modelo no define medidas: hay que agregar con las columnas."]

    profiled = card.get("profile", {})
    with_values = [k for k, v in profiled.items() if v.get("values")]
    if with_values:
        lines += ["", f"COLUMNAS DE CORTE PERFILADAS ({len(with_values)})"]
        for key in with_values[:10]:
            vals = profiled[key]["values"]
            preview = ", ".join(vals[:6]) + (" ..." if len(vals) > 6 else "")
            lines.append(f"  {key}: {preview}")

    lines += ["", ("Para preguntas de negocio: confirma nombres con search_model y "
                   "valores con resolve_values antes de escribir DAX."),
              "Para preguntas de modelado: usa explain_model."]
    return "\n".join(lines)


# --- querying ----------------------------------------------------------------

@tool
def setup_status() -> str:
    """Where the setup flow currently stands and what the next step is."""
    s = state.load()
    try:
        acc = account()
        login = f"OK ({acc.get('user', {}).get('name')})"
    except AuthError:
        return "PASO 0 pendiente: no hay sesion de Azure. Usa check_azure_login."
    ws = s.get("workspace_name") or "-- sin elegir --"
    model = s.get("model_name") or "-- sin elegir --"
    learned = bool(s.get("model_id") and state.read_card(s["model_id"]))
    lines = [
        f"  0. Sesion Azure     : {login}",
        f"  1-2. Area de trabajo: {ws}",
        f"  3-4. Modelo         : {model}",
        f"  5. Modelo analizado : {'OK' if learned else 'pendiente'}",
    ]
    if not s.get("workspace_id"):
        nxt = "list_workspaces"
    elif not s.get("model_id"):
        nxt = "list_models"
    elif not learned:
        nxt = "learn_model"
    else:
        nxt = "ninguno: ya podes hacer preguntas de negocio"
    return "ESTADO DE LA CONEXION\n\n" + "\n".join(lines) + f"\n\nSiguiente paso: {nxt}"


@tool
def get_model_schema(table: str | None = None, include_hidden: bool = False) -> str:
    """Full schema of the active model, or of one table. Use before writing DAX."""
    s, err = _session_or_error("learn")
    if err:
        return err
    card = state.read_card(s["model_id"])
    tables = card["tables"]
    if table:
        tables = [t for t in tables if t["name"].lower() == table.lower()]
        if not tables:
            names = ", ".join(t["name"] for t in card["tables"])
            return f"No existe la tabla '{table}'. Tablas del modelo: {names}"
    out = []
    for t in tables:
        out.append(f"TABLA {t['name']}" + (f" - {t['description']}" if t["description"] else ""))
        for c in t["columns"]:
            if c["hidden"] and not include_hidden:
                continue
            key = f'{t["name"]}[{c["name"]}]'
            info = card.get("profile", {}).get(key, {})
            extra = f"  ({info['distinct']} valores distintos)" if info.get("distinct") else ""
            desc = f" - {c['description']}" if c.get("description") else ""
            out.append(f"  col  [{c['name']}] {c['dataType'] or '?'}{extra}{desc}")
        for m in t["measures"]:
            if m["hidden"] and not include_hidden:
                continue
            out.append(f"  MED  [{m['name']}]")
    if card["relationships"]:
        out += ["", "RELACIONES"]
        for r in card["relationships"]:
            flag = "" if r.get("active", True) else "  (inactiva)"
            out.append(f"  {r['from']} -> {r['to']}{flag}")
    return "\n".join(out)


@tool
def search_model(query: str, limit: int = 25) -> str:
    """Fuzzy-search tables, columns and measures by name or description. Use this
    on large models instead of dumping the whole schema."""
    s, err = _session_or_error("learn")
    if err:
        return err
    card = state.read_card(s["model_id"])
    q = query.lower().strip()
    hits: list[str] = []
    for t in card["tables"]:
        if q in t["name"].lower():
            hits.append(f"TABLA  {t['name']}")
    for m in tmdl.measures(card):
        blob = f"{m['name']} {m.get('description') or ''} {m['expression']}".lower()
        if q in blob:
            desc = f" - {m['description']}" if m.get("description") else ""
            hits.append(f"MEDIDA {m['table']}[{m['name']}]{desc}")
    for c in tmdl.columns(card):
        blob = f"{c['name']} {c.get('description') or ''}".lower()
        if q in blob:
            key = f'{c["table"]}[{c["name"]}]'
            info = card.get("profile", {}).get(key, {})
            extra = f"  ({info['distinct']} distintos)" if info.get("distinct") else ""
            hits.append(f"COLUM  {key} {c['dataType'] or ''}{extra}")
    if not hits:
        return f"Sin coincidencias para '{query}'. Proba con un termino mas corto."
    shown = hits[:limit]
    tail = f"\n\n... {len(hits) - limit} coincidencias mas." if len(hits) > limit else ""
    return f"{len(hits)} coincidencias para '{query}':\n\n" + "\n".join(shown) + tail


@tool
def get_measure_definition(name: str) -> str:
    """Show a measure's DAX expression. Answers 'how is this indicator calculated?'
    without opening Power BI Desktop."""
    s, err = _session_or_error("learn")
    if err:
        return err
    card = state.read_card(s["model_id"])
    target = name.strip().strip("[]").lower()
    for m in tmdl.measures(card, include_hidden=True):
        if m["name"].lower() == target:
            desc = f"\nDescripcion: {m['description']}" if m.get("description") else ""
            return (f"MEDIDA [{m['name']}]  (tabla {m['table']}){desc}\n\n"
                    f"Expresion DAX:\n{m['expression']}")
    close = [m["name"] for m in tmdl.measures(card, include_hidden=True)
             if target in m["name"].lower()]
    if close:
        return f"No existe la medida '{name}'. Parecidas: {', '.join(close[:10])}"
    return f"No existe la medida '{name}' en este modelo."


@tool
def resolve_values(table: str, column: str, contains: str | None = None, limit: int = 50) -> str:
    """Real values of a column. Call this before filtering on a literal, so the
    filter matches what the data actually contains."""
    s, err = _session_or_error("learn")
    if err:
        return err
    card = state.read_card(s["model_id"])
    key = f"{table}[{column}]"
    cached = card.get("profile", {}).get(key, {})
    if cached.get("values") and not contains:
        return f"{key} - {cached['distinct']} valores:\n" + "\n".join(
            f"  {v}" for v in cached["values"][:limit])
    ref = _ref(table, column)
    if contains:
        safe = contains.replace('"', '""')
        dax = (f'EVALUATE TOPN({limit}, FILTER(VALUES({ref}), '
               f'SEARCH("{safe}", {ref}, 1, 0) > 0))')
    else:
        dax = f"EVALUATE TOPN({limit}, VALUES({ref}))"
    try:
        res = fabric.execute_dax(s["workspace_id"], s["model_id"], dax)
    except (AuthError, fabric.FabricError) as e:
        return f"Error: {e}"
    values = [str(next(iter(r.values()))) for r in res["rows"] if r]
    if not values:
        return f"{key}: sin valores que coincidan."
    return f"{key} - {len(values)} valores:\n" + "\n".join(f"  {v}" for v in values)


@tool
def run_dax(query: str) -> str:
    """Execute a read-only DAX query against the active model. Must start with
    EVALUATE or DEFINE; anything else is rejected. Always aggregate rather than
    pulling detail rows. Results honour the model's Row Level Security."""
    s, err = _session_or_error("learn")
    if err:
        return err
    try:
        res = fabric.execute_dax(s["workspace_id"], s["model_id"], query)
    except (AuthError, fabric.FabricError) as e:
        return f"Error: {e}\n\nConsulta enviada:\n{query}"
    rows = res["rows"]
    if not rows:
        return f"La consulta no devolvio filas.\n\nDAX ejecutado:\n{query}"
    truncated = len(rows) > MAX_ROWS
    payload = json.dumps(rows[:MAX_ROWS], ensure_ascii=False, indent=2, default=str)
    note = (f"\n\nSe muestran {MAX_ROWS} de {len(rows)} filas. Agrega mas para reducir el detalle."
            if truncated else "")
    return f"{len(rows)} filas.\n\nDAX ejecutado:\n{query}\n\nResultado:\n{payload}{note}"


@tool
def explain_model() -> str:
    """Explain how the semantic model is built: which tables are facts, which are
    dimensions, how they relate, what shape the schema has, and what to watch out
    for. Use this for modelling questions, not for data questions."""
    s, err = _session_or_error("learn")
    if err:
        return err
    card = state.read_card(s["model_id"])
    header = [
        f"ARQUITECTURA DE '{card['model']['name']}'",
        (f"Area de trabajo: {card['workspace']['name']}  |  "
         f"Almacenamiento: {card['storage_mode']}"),
        "",
    ]
    return "\n".join(header + _anatomy(card))


@tool
def describe_table(table: str) -> str:
    """Explain one table: what role it plays in the model, how it connects to the
    rest, its columns and its measures."""
    s, err = _session_or_error("learn")
    if err:
        return err
    card = state.read_card(s["model_id"])
    match = next((t for t in card["tables"] if t["name"].lower() == table.lower()), None)
    if not match:
        names = ", ".join(t["name"] for t in card["tables"])
        return f"No existe la tabla '{table}'. Tablas del modelo: {names}"

    role = next(r for r in tmdl.classify_tables(card) if r["name"] == match["name"])
    rows = card.get("row_counts", {}).get(match["name"])
    out = [
        f"TABLA {match['name']}",
        f"  Rol      : {role['role']}  ({role['why']})",
        f"  Tamano   : {_fmt(rows)} filas" if rows is not None else "  Tamano   : desconocido",
        f"  Contenido: {role['columns']} columnas, {role['measures']} medidas",
    ]
    if match["description"]:
        out.append(f"  Nota     : {match['description']}")
    if role["points_to"]:
        out.append(f"  Se conecta a: {', '.join(role['points_to'])}")
    if role["referenced_by"]:
        out.append(f"  La usan     : {', '.join(role['referenced_by'])}")

    out += ["", "COLUMNAS"]
    for c in match["columns"]:
        if c["hidden"]:
            continue
        key = f'{match["name"]}[{c["name"]}]'
        info = card.get("profile", {}).get(key, {})
        extra = f"  ({info['distinct']} valores distintos)" if info.get("distinct") else ""
        desc = f" - {c['description']}" if c.get("description") else ""
        out.append(f"  [{c['name']}] {c['dataType'] or '?'}{extra}{desc}")
    if match["measures"]:
        out += ["", "MEDIDAS"]
        out += [f"  [{m['name']}]" for m in match["measures"] if not m["hidden"]]
    return "\n".join(out)


@tool
def reset_session() -> str:
    """Forget the selected workspace and model to start the setup flow again.
    Cached model metadata is kept."""
    state.reset()
    return "Conexion reiniciada. Empeza de nuevo con check_azure_login."


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
