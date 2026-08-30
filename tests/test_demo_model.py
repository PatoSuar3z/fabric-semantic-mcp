"""The demo model doubles as the test fixture.

Building it here and reading it back through the parser checks two things at
once: that the demo deploys a schema shaped the way its documentation claims,
and that the parser handles a realistic model rather than a hand-written stub.
No network and no Fabric tenant are involved.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from demo import build  # noqa: E402
from fabric_semantic_mcp import tmdl  # noqa: E402

ROW_COUNTS = {"Ventas": 5000, "Producto": 20, "Cliente": 50, "Region": 6,
              "Calendario": 730, "Metas": 4, "Medidas": 1}


@pytest.fixture(scope="module")
def card():
    c = tmdl.build_card(build.parts(),
                        {"id": "d", "displayName": "Demo Ventas"},
                        {"id": "w", "displayName": "Sandbox"})
    c["row_counts"] = ROW_COUNTS
    return c


@pytest.fixture(scope="module")
def roles(card):
    return {r["name"]: r["role"] for r in tmdl.classify_tables(card)}


def test_every_table_is_parsed(card):
    assert {t["name"] for t in card["tables"]} == set(ROW_COUNTS)


def test_the_fact_table_is_found(roles):
    assert roles["Ventas"] == "hecho"


def test_dimensions_are_found(roles):
    assert roles["Producto"] == "dimension"
    assert roles["Cliente"] == "dimension"


def test_the_reversed_relationship_still_reads_as_a_dimension(roles):
    """Region's relationship is authored backwards on purpose."""
    assert roles["Region"] == "dimension"


def test_the_date_dimension_is_recognised(roles):
    assert roles["Calendario"] == "dimension de fecha"


def test_the_measure_container_is_recognised(roles):
    assert roles["Medidas"] == "contenedor de medidas"


def test_the_disconnected_table_is_flagged(roles):
    assert roles["Metas"] == "desconectada"


def test_the_shape_is_a_star(card):
    shape, _ = tmdl.schema_shape(tmdl.classify_tables(card))
    assert shape == "estrella"


def test_measures_carry_their_dax_and_descriptions(card):
    measures = {m["name"]: m for m in tmdl.measures(card)}
    assert set(measures) == {"Ventas", "Unidades Vendidas", "Ticket Promedio",
                             "Ventas Anio Anterior", "Crecimiento %"}
    assert measures["Ventas"]["expression"] == "SUM(Ventas[Importe])"
    assert "DATEADD" in measures["Ventas Anio Anterior"]["expression"]
    assert measures["Ticket Promedio"]["description"]


def test_warnings_name_the_disconnected_table(card):
    warnings = " ".join(tmdl.model_warnings(card, tmdl.classify_tables(card)))
    assert "Metas" in warnings
    assert "bidireccional" in warnings


def test_the_payload_is_a_valid_create_item_body():
    body = build.payload("Demo Ventas")
    assert body["type"] == "SemanticModel"
    paths = {p["path"] for p in body["definition"]["parts"]}
    assert "definition.pbism" in paths
    assert "definition/model.tmdl" in paths
    assert all(p["payloadType"] == "InlineBase64" for p in body["definition"]["parts"])
