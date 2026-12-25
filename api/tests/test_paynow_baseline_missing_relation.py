"""Regression contract for the read-only Paynow baseline inventory.

A missing relation is a release blocker, not a reason to omit the relation
from the inventory. Keep the target list on the left side of the catalog join.
"""
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PAYNOW_INVENTORY = ROOT / "supabase" / "rehearsal" / "paynow_baseline_inventory.sql"


def test_missing_paynow_relation_remains_visible_in_baseline_inventory():
    sql = PAYNOW_INVENTORY.read_text(encoding="utf-8").lower()

    # Resolve each expected relation independently, including absent relations.
    assert "to_regclass(qualified_name)" in sql
    assert "from target_relations" in sql
    assert "from resolved r" in sql

    # LEFT JOIN is essential: an INNER JOIN would silently drop a missing
    # relation, allowing staging/prod schema drift to disappear from the report.
    assert "left join pg_class c on c.oid = r.relation" in sql
    assert "r.relation is not null as relation_exists" in sql

    for relation in (
        "public.paynow_attempts",
        "public.payments",
        "public.payment_allocations",
        "public.invoices",
        "public.students",
    ):
        assert relation in sql
