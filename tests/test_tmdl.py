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


REVERSED = """relationship r1
\tcrossFilteringBehavior: bothDirections
\ttoCardinality: many
\tfromColumn: Categorias.Codigo
\ttoColumn: Ventas.Categoria

relationship r2
\tfromColumn: Ventas.Region
\ttoColumn: Regiones.Region
"""

FACT = (
    "table Ventas\n\tcolumn Region\n\t\tdataType: string\n"
    "\n\tcolumn Categoria\n\t\tdataType: string\n"
)
DIM1 = "table Regiones\n\tcolumn Region\n\t\tdataType: string\n"
DIM2 = "table Categorias\n\tcolumn Codigo\n\t\tdataType: string\n"


def _reversed_card(row_counts=None):
    parts = {
        "definition/tables/Ventas.tmdl": FACT,
        "definition/tables/Regiones.tmdl": DIM1,
        "definition/tables/Categorias.tmdl": DIM2,
        "definition/relationships.tmdl": REVERSED,
    }
    card = tmdl.build_card(parts, {"id": "m", "displayName": "D"}, {"id": "w", "displayName": "W"})
    card["row_counts"] = row_counts or {}
    return card


def test_reversed_relationship_is_read_by_cardinality():
    """A relationship authored in reverse must not turn the fact into a dimension."""
    roles = {r["name"]: r["role"] for r in tmdl.classify_tables(_reversed_card())}
    assert roles["Ventas"] == "hecho"
    assert roles["Categorias"] == "dimension"
    assert roles["Regiones"] == "dimension"


def test_many_one_normalises_direction():
    rels = tmdl.parse_relationships(REVERSED)
    assert tmdl.many_one(rels[0]) == ("Ventas", "Categorias")
    assert tmdl.many_one(rels[1]) == ("Ventas", "Regiones")


def test_reversed_model_is_a_star_not_a_snowflake():
    shape, _ = tmdl.schema_shape(tmdl.classify_tables(_reversed_card()))
    assert shape == "estrella"


def test_size_breaks_the_tie_when_a_table_looks_mid_chain():
    """Even with contradictory cardinalities, the dominant table is the fact."""
    parts_rel = REVERSED.replace("\ttoCardinality: many\n", "")
    parts = {
        "definition/tables/Ventas.tmdl": FACT,
        "definition/tables/Regiones.tmdl": DIM1,
        "definition/tables/Categorias.tmdl": DIM2,
        "definition/relationships.tmdl": parts_rel,
    }
    card = tmdl.build_card(parts, {"id": "m", "displayName": "D"}, {"id": "w", "displayName": "W"})
    card["row_counts"] = {"Ventas": 2_000_000, "Regiones": 12, "Categorias": 6}
    roles = {r["name"]: r["role"] for r in tmdl.classify_tables(card)}
    assert roles["Ventas"] == "hecho"
