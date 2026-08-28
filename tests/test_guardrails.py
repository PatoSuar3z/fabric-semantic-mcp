import pytest

from fabric_semantic_mcp.fabric import FabricError, validate_dax

ALLOWED = [
    "EVALUATE ROW(\"x\", 1)",
    "  evaluate VALUES(T[C])",
    "DEFINE MEASURE T[m] = 1 EVALUATE ROW(\"x\", [m])",
    "// solo lectura\nEVALUATE VALUES(T[C])",
    "/* bloque */ EVALUATE VALUES(T[C])",
]

REJECTED = [
    "",
    "   ",
    "DELETE FROM T",
    "DROP TABLE T",
    "CALCULATE(SUM(T[C]))",
    "-- EVALUATE\nCREATE TABLE x",
    "// EVALUATE\nALTER MODEL",
]


@pytest.mark.parametrize("dax", ALLOWED)
def test_read_only_queries_pass(dax):
    validate_dax(dax)


@pytest.mark.parametrize("dax", REJECTED)
def test_everything_else_is_rejected(dax):
    with pytest.raises(FabricError):
        validate_dax(dax)


def test_comments_cannot_smuggle_a_write():
    """A comment that merely mentions EVALUATE must not make the query pass."""
    with pytest.raises(FabricError):
        validate_dax("/* EVALUATE */ TRUNCATE TABLE T")
