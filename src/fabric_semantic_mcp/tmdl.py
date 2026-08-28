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
