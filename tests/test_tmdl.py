from fabric_semantic_mcp import tmdl

TABLE = """table Ventas
\tlineageTag: abc

\t/// Monto facturado sin impuestos
\tcolumn Importe
\t\tdataType: double
\t\tsummarizeBy: sum

\tcolumn Region
\t\tdataType: string

\tcolumn Interno
\t\tdataType: string
\t\tisHidden

\t/// Total vendido en el periodo
\tmeasure 'Total Ventas' = SUM(Ventas[Importe])
\t\tformatString: #,0

\tmeasure Margen =
\t\t\tVAR bruto = [Total Ventas]
\t\t\tRETURN bruto * 0.3
\t\tformatString: 0.0%

\tpartition Ventas-1 = m
\t\tmode: import
"""

RELS = """relationship r1
\tfromColumn: Ventas.Region
\ttoColumn: Regiones.Region

relationship r2
\tfromColumn: Ventas.Fecha
\ttoColumn: LocalDateTable_x.Date
"""


def _card():
    parts = {
        "definition/tables/Ventas.tmdl": TABLE,
        "definition/tables/LocalDateTable_x.tmdl": "table LocalDateTable_x\n",
        "definition/relationships.tmdl": RELS,
    }
    return tmdl.build_card(parts, {"id": "m", "displayName": "Demo"},
                           {"id": "w", "displayName": "WS"})


def test_auto_date_tables_are_dropped():
    card = _card()
    assert [t["name"] for t in card["tables"]] == ["Ventas"]


def test_columns_and_hidden_flag():
    card = _card()
    visible = {c["name"] for c in tmdl.columns(card)}
    assert visible == {"Importe", "Region"}
    assert "Interno" in {c["name"] for c in tmdl.columns(card, include_hidden=True)}


def test_column_description_and_type():
    card = _card()
    importe = next(c for c in tmdl.columns(card) if c["name"] == "Importe")
    assert importe["dataType"] == "double"
    assert importe["description"] == "Monto facturado sin impuestos"


def test_single_line_measure():
    card = _card()
    m = next(m for m in tmdl.measures(card) if m["name"] == "Total Ventas")
    assert m["expression"] == "SUM(Ventas[Importe])"
    assert m["description"] == "Total vendido en el periodo"


def test_multiline_measure_stops_before_properties():
    card = _card()
    m = next(m for m in tmdl.measures(card) if m["name"] == "Margen")
    assert "VAR bruto" in m["expression"]
    assert "RETURN bruto * 0.3" in m["expression"]
    assert "formatString" not in m["expression"]


def test_relationships_exclude_auto_date_tables():
    card = _card()
    assert card["relationships"] == [{"from": "Ventas.Region", "to": "Regiones.Region"}]


def test_storage_mode():
    assert _card()["storage_mode"] == "import"
