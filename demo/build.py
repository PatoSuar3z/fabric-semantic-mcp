"""Build the TMDL definition of a small, self-contained demo semantic model.

The model exists so anyone can exercise this tool without access to a real
tenant, and so the test suite can run against a realistic schema offline. Its
data is generated deterministically inside Power Query, so no external source is
needed and every deployment produces identical numbers.

The shape is deliberate. It is a star schema, but it also carries the two things
that break naive schema readers:

  - one relationship authored in reverse (`toCardinality: many`)
  - a table with no relationships at all

A demo model that only contained the happy path would not be worth testing.
"""
from __future__ import annotations

import base64
import json

CATEGORIES = ["Bebidas", "Snacks", "Lacteos", "Congelados"]
SEGMENTS = ["Mayorista", "Minorista", "Online"]
FACT_ROWS = 5000


def _m(expression: str) -> str:
    """Indent a Power Query expression to the depth TMDL expects."""
    return "\n".join("\t\t\t\t" + line for line in expression.strip().splitlines())


def _table(name: str, columns: list[tuple[str, str, str]], source: str,
           measures: str = "", description: str = "") -> str:
    """Render one table part. Columns are (name, dataType, format-or-empty)."""
    out = []
    if description:
        out.append(f"/// {description}")
    out.append(f"table {name}")
    out.append("")
    for col, dtype, fmt in columns:
        out.append(f"\tcolumn {col}")
        out.append(f"\t\tdataType: {dtype}")
        if fmt:
            out.append(f"\t\tformatString: {fmt}")
        out.append("\t\tsummarizeBy: none")
        out.append(f"\t\tsourceColumn: {col}")
        out.append("")
    if measures:
        out.append(measures)
    out.append(f"\tpartition {name} = m")
    out.append("\t\tmode: import")
    out.append("\t\tsource =")
    out.append(_m(source))
    out.append("")
    return "\n".join(out)


VENTAS_M = f"""
let
    Indices = {{1..{FACT_ROWS}}},
    Filas = List.Transform(Indices, each
        let
            i = _,
            fecha = Date.AddDays(#date(2025, 1, 1), Number.Mod(i * 7, 730)),
            producto = "P" & Text.PadStart(Text.From(Number.Mod(i * 13, 20) + 1), 3, "0"),
            cliente = "C" & Text.PadStart(Text.From(Number.Mod(i * 29, 50) + 1), 3, "0"),
            region = "R" & Text.From(Number.Mod(i * 3, 6) + 1),
            unidades = Number.Mod(i * 17, 40) + 1,
            precio = 5 + Number.Mod(i * 11, 95)
        in
            {{fecha, producto, cliente, region, unidades, unidades * precio}}
    ),
    Tabla = #table(
        type table [Fecha = date, ProductoID = text, ClienteID = text,
                    RegionID = text, Unidades = Int64.Type, Importe = number],
        Filas
    )
in
    Tabla
"""

PRODUCTO_M = f"""
let
    Categorias = {json.dumps(CATEGORIES, ensure_ascii=False).replace("[", "{{").replace("]", "}}")},
    Tabla = #table(
        type table [ProductoID = text, Producto = text, Categoria = text],
        List.Transform({{1..20}}, each
            {{"P" & Text.PadStart(Text.From(_), 3, "0"),
              "Producto " & Text.From(_),
              Categorias{{Number.Mod(_, 4)}}}}
        )
    )
in
    Tabla
"""

CLIENTE_M = f"""
let
    Segmentos = {json.dumps(SEGMENTS, ensure_ascii=False).replace("[", "{{").replace("]", "}}")},
    Tabla = #table(
        type table [ClienteID = text, Cliente = text, Segmento = text],
        List.Transform({{1..50}}, each
            {{"C" & Text.PadStart(Text.From(_), 3, "0"),
              "Cliente " & Text.From(_),
              Segmentos{{Number.Mod(_, 3)}}}}
        )
    )
in
    Tabla
"""

REGION_M = """
let
    Tabla = #table(
        type table [RegionID = text, Region = text, Pais = text],
        {
            {"R1", "Norte", "Chile"},
            {"R2", "Centro", "Chile"},
            {"R3", "Sur", "Chile"},
            {"R4", "Cuyo", "Argentina"},
            {"R5", "Pampeana", "Argentina"},
            {"R6", "Costa", "Peru"}
        }
    )
in
    Tabla
"""

CALENDARIO_M = """
let
    Dias = List.Dates(#date(2025, 1, 1), 730, #duration(1, 0, 0, 0)),
    Tabla = #table(
        type table [Fecha = date, Anio = Int64.Type, Mes = Int64.Type,
                    Trimestre = text, NombreMes = text],
        List.Transform(Dias, each
            {_, Date.Year(_), Date.Month(_),
             "Q" & Text.From(Date.QuarterOfYear(_)),
             Date.ToText(_, [Format = "MMMM", Culture = "es-ES"])}
        )
    )
in
    Tabla
"""

METAS_M = """
let
    Tabla = #table(
        type table [Categoria = text, Anio = Int64.Type, MetaAnual = number],
        {
            {"Bebidas", 2026, 1200000},
            {"Snacks", 2026, 900000},
            {"Lacteos", 2026, 750000},
            {"Congelados", 2026, 600000}
        }
    )
in
    Tabla
"""

MEDIDAS_M = """
let
    Tabla = #table(type table [Columna = text], {{"-"}})
in
    Tabla
"""

MEASURES = """\t/// Importe total vendido.
\tmeasure Ventas = SUM(Ventas[Importe])
\t\tformatString: #,0

\t/// Cantidad de unidades vendidas.
\tmeasure 'Unidades Vendidas' = SUM(Ventas[Unidades])
\t\tformatString: #,0

\t/// Venta promedio por cliente distinto en el contexto actual.
\tmeasure 'Ticket Promedio' = DIVIDE([Ventas], DISTINCTCOUNT(Ventas[ClienteID]))
\t\tformatString: #,0.00

\t/// Ventas del mismo periodo del anio anterior.
\tmeasure 'Ventas Anio Anterior' =
\t\t\tCALCULATE([Ventas], DATEADD(Calendario[Fecha], -1, YEAR))
\t\tformatString: #,0

\t/// Variacion porcentual contra el anio anterior.
\tmeasure 'Crecimiento %' =
\t\t\tDIVIDE([Ventas] - [Ventas Anio Anterior], [Ventas Anio Anterior])
\t\tformatString: 0.0%

"""

RELATIONSHIPS = """relationship rel-ventas-producto
\tfromColumn: Ventas.ProductoID
\ttoColumn: Producto.ProductoID

relationship rel-ventas-cliente
\tfromColumn: Ventas.ClienteID
\ttoColumn: Cliente.ClienteID

relationship rel-ventas-calendario
\tfromColumn: Ventas.Fecha
\ttoColumn: Calendario.Fecha

relationship rel-region-ventas
\tcrossFilteringBehavior: bothDirections
\ttoCardinality: many
\tfromColumn: Region.RegionID
\ttoColumn: Ventas.RegionID
"""

TABLE_ORDER = ["Ventas", "Producto", "Cliente", "Region", "Calendario", "Metas", "Medidas"]


def tables() -> dict[str, str]:
    return {
        "Ventas": _table(
            "Ventas",
            [("Fecha", "dateTime", "Short Date"), ("ProductoID", "string", ""),
             ("ClienteID", "string", ""), ("RegionID", "string", ""),
             ("Unidades", "int64", "0"), ("Importe", "double", "#,0.00")],
            VENTAS_M,
            description="Hechos: una fila por venta.",
        ),
        "Producto": _table(
            "Producto",
            [("ProductoID", "string", ""), ("Producto", "string", ""),
             ("Categoria", "string", "")],
            PRODUCTO_M, description="Dimension de producto.",
        ),
        "Cliente": _table(
            "Cliente",
            [("ClienteID", "string", ""), ("Cliente", "string", ""),
             ("Segmento", "string", "")],
            CLIENTE_M, description="Dimension de cliente.",
        ),
        "Region": _table(
            "Region",
            [("RegionID", "string", ""), ("Region", "string", ""), ("Pais", "string", "")],
            REGION_M,
            description="Dimension de region. Su relacion esta definida al reves a proposito.",
        ),
        "Calendario": _table(
            "Calendario",
            [("Fecha", "dateTime", "Short Date"), ("Anio", "int64", "0"),
             ("Mes", "int64", "0"), ("Trimestre", "string", ""), ("NombreMes", "string", "")],
            CALENDARIO_M, description="Dimension de fecha.",
        ),
        "Metas": _table(
            "Metas",
            [("Categoria", "string", ""), ("Anio", "int64", "0"),
             ("MetaAnual", "double", "#,0")],
            METAS_M,
            description="Sin relaciones a proposito: filtrar por ella no afecta a las medidas.",
        ),
        "Medidas": _table(
            "Medidas", [("Columna", "string", "")], MEDIDAS_M, measures=MEASURES,
            description="Contenedor de medidas: no tiene datos propios.",
        ),
    }


def model_tmdl() -> str:
    refs = "\n".join(f"ref table {name}" for name in TABLE_ORDER)
    order = json.dumps(TABLE_ORDER)
    return (
        "model Model\n"
        "\tculture: es-ES\n"
        "\tdefaultPowerBIDataSourceVersion: powerBI_V3\n"
        "\tsourceQueryCulture: es-ES\n"
        "\tdataAccessOptions\n"
        "\t\tlegacyRedirects\n"
        "\t\treturnErrorValuesAsNull\n"
        "\n"
        f"annotation PBI_QueryOrder = {order}\n"
        "\n"
        f"{refs}\n"
    )


def parts() -> dict[str, str]:
    """The complete definition, as path -> text."""
    out = {
        "definition.pbism": json.dumps({
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/"
                       "semanticModel/definitionProperties/1.0.0/schema.json",
            "version": "4.2",
            "settings": {},
        }, indent=2),
        "definition/database.tmdl": "database\n\tcompatibilityLevel: 1567\n",
        "definition/model.tmdl": model_tmdl(),
        "definition/relationships.tmdl": RELATIONSHIPS,
    }
    for name, text in tables().items():
        out[f"definition/tables/{name}.tmdl"] = text
    return out


def payload(display_name: str = "Demo Ventas") -> dict:
    """The body for the Fabric create-item call."""
    return {
        "displayName": display_name,
        "type": "SemanticModel",
        "definition": {
            "parts": [
                {"path": path,
                 "payload": base64.b64encode(text.encode("utf-8")).decode("ascii"),
                 "payloadType": "InlineBase64"}
                for path, text in parts().items()
            ]
        },
    }
