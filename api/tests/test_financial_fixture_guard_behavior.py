"""Behavioral tests for the financial rehearsal's populated-fixture fail-closed guard.

The guard currently lives inside the rehearsal runner. Extract its function AST
so these tests execute the real implementation without connecting to PostgreSQL.
"""
import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "rehearse_financial_migration.py"


class CountResult:
    def __init__(self, value):
        self.value = value

    def fetchone(self):
        return (self.value,)


class FakeDatabase:
    def __init__(self, counts):
        self.counts = counts
        self.queries = []

    def execute(self, sql):
        self.queries.append(sql)
        table = sql.rsplit(".", 1)[-1].rstrip("}").strip()
        return CountResult(self.counts[table])


def load_guard():
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    matches = [
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "assert_populated_financial_fixtures"
    ]
    assert len(matches) == 1, "the rehearsal must define exactly one fixture guard"
    module = ast.Module(body=[matches[0]], type_ignores=[])
    namespace = {}
    exec(compile(ast.fix_missing_locations(module), str(SCRIPT), "exec"), namespace)
    return namespace[matches[0].name]


def test_fixture_guard_accepts_exact_seeded_minimums():
    db = FakeDatabase({
        "invoices": 3,
        "payments": 2,
        "payment_allocations": 1,
    })

    load_guard()(db)

    assert len(db.queries) == 3


@pytest.mark.parametrize(
    ("counts", "expected"),
    [
        (
            {"invoices": 0, "payments": 0, "payment_allocations": 0},
            ["invoices (0/3)", "payments (0/2)", "payment_allocations (0/1)"],
        ),
        (
            {"invoices": 2, "payments": 2, "payment_allocations": 1},
            ["invoices (2/3)"],
        ),
        (
            {"invoices": 3, "payments": 1, "payment_allocations": 1},
            ["payments (1/2)"],
        ),
        (
            {"invoices": 3, "payments": 2, "payment_allocations": 0},
            ["payment_allocations (0/1)"],
        ),
    ],
)
def test_fixture_guard_rejects_empty_or_partially_seeded_tables(counts, expected):
    db = FakeDatabase(counts)

    with pytest.raises(RuntimeError) as error:
        load_guard()(db)

    message = str(error.value)
    assert "below the seeded minimum (actual/required)" in message
    for detail in expected:
        assert detail in message
