"""Parse a model's TMDL definition into a compact 'model card'.

This is how the tool learns a model. The executeQueries API blocks the INFO.*
metadata functions, so the schema is read from the TMDL parts returned by the
Fabric getDefinition endpoint instead. TMDL also carries each measure's DAX
expression, which INFO.* would not have given us.
"""
from __future__ import annotations

import re

# Power BI silently creates one hidden date table per date column. They are
# noise for a business question, so they never reach the model card.
AUTO_TABLE = re.compile(r"^(LocalDateTable_|DateTableTemplate_)", re.IGNORECASE)

PROPERTY = re.compile(
    r"^\s*(lineageTag|formatString|displayFolder|isHidden|summarizeBy|sourceColumn|"
    r"dataType|dataCategory|annotation|changedProperty|sortByColumn|isDataTypeInferred|"
    r"relatedColumnDetails|extendedProperty|isNameInferred|alternateOf|kpi)\b"
)


def _unquote(name: str) -> str:
    name = name.strip()
    if len(name) >= 2 and name[0] == "'" and name[-1] == "'":
        return name[1:-1].replace("''", "'")
    return name


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip("\t "))


def parse_table(text: str) -> dict | None:
    """Parse one definition/tables/*.tmdl part."""
    lines = text.splitlines()
    table: dict | None = None
    pending_doc: list[str] = []
    i = 0

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if stripped.startswith("///"):
            pending_doc.append(stripped[3:].strip())
            i += 1
            continue

        m = re.match(r"^table\s+(.+?)\s*$", line)
        if m and _indent(line) == 0:
            table = {
                "name": _unquote(m.group(1)),
                "description": " ".join(pending_doc) or None,
                "columns": [],
                "measures": [],
                "mode": None,
                "hidden": False,
            }
            pending_doc = []
            i += 1
            continue

        if table is None:
            i += 1
            continue

        m = re.match(r"^\s*column\s+(.+?)\s*$", line)
        if m:
            col = {
                "name": _unquote(m.group(1)),
                "description": " ".join(pending_doc) or None,
                "dataType": None,
                "hidden": False,
            }
            pending_doc = []
            j = i + 1
            base = _indent(line)
            while j < len(lines) and (not lines[j].strip() or _indent(lines[j]) > base):
                s = lines[j].strip()
                if s.startswith("dataType:"):
                    col["dataType"] = s.split(":", 1)[1].strip()
                elif s.startswith("isHidden"):
                    col["hidden"] = True
                j += 1
            table["columns"].append(col)
            i = j
            continue

        m = re.match(r"^\s*measure\s+(.+?)\s*=\s*(.*)$", line)
        if m:
            base = _indent(line)
            expr_parts = [m.group(2).strip()] if m.group(2).strip() else []
            j = i + 1
            while j < len(lines):
                nxt = lines[j]
                if not nxt.strip():
                    j += 1
                    continue
                if _indent(nxt) <= base or PROPERTY.match(nxt):
                    break
                expr_parts.append(nxt.strip())
                j += 1
            hidden = False
            k = j
            while k < len(lines) and (not lines[k].strip() or _indent(lines[k]) > base):
                if lines[k].strip().startswith("isHidden"):
                    hidden = True
                k += 1
            table["measures"].append({
                "name": _unquote(m.group(1)),
                "table": table["name"],
                "description": " ".join(pending_doc) or None,
                "expression": "\n".join(expr_parts).strip(),
                "hidden": hidden,
            })
            pending_doc = []
            i = j
            continue

        if re.match(r"^\s*partition\s+", line):
            j = i + 1
            base = _indent(line)
            while j < len(lines) and (not lines[j].strip() or _indent(lines[j]) > base):
                s = lines[j].strip()
                if s.startswith("mode:"):
                    table["mode"] = s.split(":", 1)[1].strip()
                    break
                j += 1

        if stripped.startswith("isHidden") and _indent(line) == 1:
            table["hidden"] = True

        pending_doc = []
        i += 1

    return table


def parse_relationships(text: str) -> list[dict]:
    rels: list[dict] = []
    current: dict = {}
    for line in text.splitlines():
        if re.match(r"^relationship\s+", line):
            if current.get("from") and current.get("to"):
                rels.append(current)
            current = {}
            continue
        s = line.strip()
        if s.startswith("fromColumn:"):
            current["from"] = s.split(":", 1)[1].strip()
        elif s.startswith("toColumn:"):
            current["to"] = s.split(":", 1)[1].strip()
        elif s.startswith("crossFilteringBehavior:"):
            current["crossFilter"] = s.split(":", 1)[1].strip()
        elif s.startswith("isActive:"):
            current["active"] = s.split(":", 1)[1].strip() != "false"
        elif s.startswith("fromCardinality:"):
            current["fromCardinality"] = s.split(":", 1)[1].strip()
        elif s.startswith("toCardinality:"):
            current["toCardinality"] = s.split(":", 1)[1].strip()
    if current.get("from") and current.get("to"):
        rels.append(current)
    return rels


def build_card(parts: dict[str, str], model: dict, workspace: dict) -> dict:
    """Turn raw TMDL parts into the structured model card."""
    tables: list[dict] = []
    for path, text in parts.items():
        if not path.startswith("definition/tables/") or not path.endswith(".tmdl"):
            continue
        parsed = parse_table(text)
        if parsed and not AUTO_TABLE.match(parsed["name"]):
            tables.append(parsed)

    rels = []
    if "definition/relationships.tmdl" in parts:
        rels = [
            r for r in parse_relationships(parts["definition/relationships.tmdl"])
            if not AUTO_TABLE.match(r["from"].split(".")[0])
            and not AUTO_TABLE.match(r["to"].split(".")[0])
        ]

    modes = {t["mode"] for t in tables if t["mode"]}
    storage = "DirectLake" if "directLake" in modes else (
        "Mixto" if len(modes) > 1 else (next(iter(modes), None) or "desconocido")
    )

    tables.sort(key=lambda t: (-len(t["columns"]), t["name"].lower()))
    return {
        "workspace": {"id": workspace.get("id"), "name": workspace.get("displayName")},
        "model": {"id": model.get("id"), "name": model.get("displayName"),
                  "description": model.get("description") or None},
        "storage_mode": storage,
        "tables": tables,
        "relationships": rels,
        "profile": {},
    }


def measures(card: dict, include_hidden: bool = False) -> list[dict]:
    out = []
    for t in card["tables"]:
        for m in t["measures"]:
            if include_hidden or not m["hidden"]:
                out.append(m)
    return out


def columns(card: dict, include_hidden: bool = False) -> list[dict]:
    out = []
    for t in card["tables"]:
        for c in t["columns"]:
            if include_hidden or not c["hidden"]:
                out.append({**c, "table": t["name"]})
    return out


# --- model architecture -------------------------------------------------------
# The TMDL already carries everything needed to explain how a model is built.
# What follows reads the relationship topology to tell facts from dimensions,
# so the user can understand the model, not just query it.

_REF = re.compile(r"^\s*('(?:[^']|'')*'|[^.]+)\.(.+?)\s*$")


def split_ref(ref: str) -> tuple[str, str]:
    """Split 'Table.Column' or ''Table name'.Column' into its two parts."""
    m = _REF.match(ref or "")
    if not m:
        return ref, ""
    return _unquote(m.group(1)), _unquote(m.group(2))


def many_one(rel: dict) -> tuple[str, str]:
    """Return (many side, one side) of a relationship, as table names.

    TMDL omits the cardinality in the common case, where 'from' is the many side.
    But a relationship authored in reverse carries 'toCardinality: many', and
    reading 'from' as the many side then mistakes a fact table for a dimension.
    """
    src, _ = split_ref(rel["from"])
    dst, _ = split_ref(rel["to"])
    if rel.get("toCardinality") == "many" or rel.get("fromCardinality") == "one":
        return dst, src
    return src, dst


def _is_date_table(table: dict) -> bool:
    name = table["name"].lower()
    if any(w in name for w in ("fecha", "calendar", "date", "tiempo", "time")):
        types = {(c.get("dataType") or "").lower() for c in table["columns"]}
        return bool(types & {"datetime", "date"})
    return False


def classify_tables(card: dict) -> list[dict]:
    """Assign a modelling role to every table, from the relationship topology.

    A table on the *many* side of its relationships points outward at lookup
    tables: that is a fact. A table only ever pointed *at* is a dimension. One
    that does both sits mid-chain, which is what makes a model a snowflake.
    """
    by_name = {t["name"]: t for t in card["tables"]}
    out_edges: dict[str, list[str]] = {n: [] for n in by_name}
    in_edges: dict[str, list[str]] = {n: [] for n in by_name}

    for rel in card["relationships"]:
        many, one = many_one(rel)
        if many in out_edges and one in in_edges:
            out_edges[many].append(one)
            in_edges[one].append(many)

    roles = []
    for name, table in by_name.items():  # noqa: B007
        outs, ins = out_edges[name], in_edges[name]
        n_measures = len(table["measures"])
        n_columns = len(table["columns"])

        if outs and not ins:
            role, why = "hecho", "esta del lado muchos de todas sus relaciones"
        elif outs and ins and _dominates(name, card):
            role, why = "hecho", "es la tabla mas grande y filtra a las demas"
        elif ins and not outs:
            role = "dimension de fecha" if _is_date_table(table) else "dimension"
            why = "las tablas de hechos la referencian"
        elif ins and outs:
            role, why = "dimension intermedia", "es referenciada y a la vez referencia a otra"
        elif n_measures and n_columns <= 1:
            role, why = "contenedor de medidas", "no tiene datos propios, solo medidas"
        elif n_columns <= 2:
            role, why = "tabla de parametro", "sin relaciones y con muy pocas columnas"
        else:
            role, why = "desconectada", "no participa en ninguna relacion"

        roles.append({
            "name": name, "role": role, "why": why,
            "columns": n_columns, "measures": n_measures,
            "points_to": sorted(set(outs)), "referenced_by": sorted(set(ins)),
        })

    order = {"hecho": 0, "dimension intermedia": 1, "dimension": 2,
             "dimension de fecha": 3, "contenedor de medidas": 4,
             "tabla de parametro": 5, "desconectada": 6}
    roles.sort(key=lambda r: (order.get(r["role"], 9), -r["columns"], r["name"].lower()))
    return roles


def _dominates(name: str, card: dict) -> bool:
    """True when a table is so much larger than the rest that it is the fact
    table, even though a reversed relationship makes it look mid-chain."""
    counts = card.get("row_counts") or {}
    mine = counts.get(name)
    others = [v for k, v in counts.items() if k != name]
    return bool(mine and others and mine >= 10 * max(others))


def schema_shape(roles: list[dict]) -> tuple[str, str]:
    """Name the model's shape, and say what that implies for the user."""
    facts = [r for r in roles if r["role"] == "hecho"]
    mids = [r for r in roles if r["role"] == "dimension intermedia"]
    dims = [r for r in roles if r["role"].startswith("dimension")]

    if not facts and not dims:
        return "plano", ("El modelo es una sola tabla sin relaciones: todo se "
                         "agrega sobre ella directamente.")
    if not facts:
        return "sin hechos identificables", (
            "No se detecto ninguna tabla del lado muchos. Puede ser un modelo de "
            "una sola tabla, o las relaciones pueden estar definidas al reves.")
    if mids:
        return "copo de nieve", (
            "Hay dimensiones que dependen de otras dimensiones. Los filtros se "
            "propagan en cadena, asi que conviene filtrar por la dimension mas "
            "cercana al hecho.")
    if len(facts) > 1:
        return "multiples hechos", (
            "Hay mas de una tabla de hechos. Cuidado al combinarlas en una misma "
            "consulta: solo comparten las dimensiones a las que ambas se conectan.")
    return "estrella", (
        "Una tabla de hechos rodeada de dimensiones directas. Es la forma mas "
        "simple de consultar: se agrega el hecho y se corta por cualquier dimension.")


def model_warnings(card: dict, roles: list[dict]) -> list[str]:
    """Modelling issues worth telling the user about, in plain language."""
    warnings = []
    loose = [r["name"] for r in roles if r["role"] == "desconectada"]
    if loose:
        warnings.append(
            f"Tablas sin relaciones: {', '.join(loose)}. No se pueden cruzar con el "
            "resto del modelo; filtrar por ellas no afecta a las medidas."
        )
    inactive = [r for r in card["relationships"] if not r.get("active", True)]
    if inactive:
        warnings.append(
            f"{len(inactive)} relacion(es) inactiva(s). Solo se aplican dentro de un "
            "USERELATIONSHIP, asi que por defecto no filtran."
        )
    both = [r for r in card["relationships"] if r.get("crossFilter") == "bothDirections"]
    if both:
        warnings.append(
            f"{len(both)} relacion(es) con filtro bidireccional. Pueden producir "
            "resultados inesperados al combinar dimensiones."
        )
    if not any(r["role"].startswith("dimension") for r in roles):
        warnings.append(
            "No hay dimensiones: todos los cortes salen de columnas del propio hecho."
        )
    return warnings
