"""Regression test for the post-migration Paynow index inventory."""

import ast
from pathlib import Path


def test_repaired_index_query_uses_post_migration_contract():
    script = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "rehearse_financial_migration.py"
    )
    tree = ast.parse(script.read_text(encoding="utf-8"))

    repaired_assignment = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "repaired_indexes"
            for target in node.targets
        )
    )

    execute_call = next(
        node
        for node in ast.walk(repaired_assignment)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "execute"
    )

    assert len(execute_call.args) == 2
    parameters = execute_call.args[1]
    assert isinstance(parameters, ast.Tuple)
    assert len(parameters.elts) == 1
    values = parameters.elts[0]
    assert isinstance(values, ast.Call)
    assert isinstance(values.func, ast.Name)
    assert values.func.id == "list"
    assert len(values.args) == 1
    assert isinstance(values.args[0], ast.Name)
    assert values.args[0].id == "expected_paynow_repaired_indexes"
