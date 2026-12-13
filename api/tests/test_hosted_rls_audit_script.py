"""Static safety checks for the hosted RLS inventory query."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
AUDIT_SQL = ROOT / "scripts" / "audit_hosted_rls_readiness.sql"

# These checks are intentionally conservative: a read-only inventory must not
# contain executable write/DDL keywords outside SQL comments and string literals.
SQL_COMMENTS = re.compile(r"--[^\n]*|/\*.*?\*/", re.DOTALL)
SQL_STRINGS = re.compile(r"'(?:''|[^'])*'")
WRITE_OR_DDL = re.compile(
    r"\b(insert|update|delete|merge|truncate|alter|drop|create|grant|revoke|"
    r"comment|vacuum|analyze|refresh|call|do|copy)\b",
    re.IGNORECASE,
)


def executable_sql(sql: str) -> str:
    without_comments = SQL_COMMENTS.sub(" ", sql)
    return SQL_STRINGS.sub("''", without_comments)


def test_hosted_rls_audit_is_read_only():
    sql = AUDIT_SQL.read_text(encoding="utf-8")
    normalized = executable_sql(sql).strip().lower()
    assert normalized.startswith("with public_tables as")
    assert normalized.count(";") == 1
    assert WRITE_OR_DDL.search(normalized) is None


def test_hosted_rls_audit_reports_tenant_security_controls():
    sql = AUDIT_SQL.read_text(encoding="utf-8").lower()
    for required in (
        "relrowsecurity", "relforcerowsecurity", "pg_policies",
        "policy_count", "table_owner",
    ):
        assert required in sql


def test_hosted_rls_audit_checks_all_table_privilege_classes():
    sql = AUDIT_SQL.read_text(encoding="utf-8").lower()
    roles = ("anon", "authenticated", "service_role")
    privileges = ("select", "insert", "update", "delete",
                  "truncate", "references", "trigger")
    for role in roles:
        for privilege in privileges:
            assert (
                f"has_table_privilege('{role}'" in sql
                and f"'{privilege}')" in sql
            ), f"missing {privilege} privilege audit for {role}"


def test_read_only_scanner_accepts_privilege_names_and_comments():
    sql = """
        -- UPDATE in this comment is not executable SQL.
        SELECT has_table_privilege('authenticated', 'public.students', 'UPDATE');
    """
    assert WRITE_OR_DDL.search(executable_sql(sql)) is None


def test_read_only_scanner_rejects_data_modifying_cte():
    sql = "WITH changed AS (DELETE FROM public.students RETURNING id) SELECT * FROM changed;"
    assert WRITE_OR_DDL.search(executable_sql(sql)) is not None


def test_read_only_scanner_rejects_second_write_statement():
    sql = "SELECT 1; UPDATE public.students SET active = false;"
    assert WRITE_OR_DDL.search(executable_sql(sql)) is not None


def test_read_only_scanner_ignores_quoted_text():
    sql = "SELECT 'DELETE FROM public.students' AS harmless_text;"
    assert WRITE_OR_DDL.search(executable_sql(sql)) is None


SEQUENCE_AUDIT_SQL = ROOT / "scripts" / "audit_hosted_sequence_privileges.sql"


def test_hosted_sequence_audit_is_read_only():
    sql = SEQUENCE_AUDIT_SQL.read_text(encoding="utf-8")
    normalized = executable_sql(sql).strip().lower()
    assert normalized.startswith("with public_sequences as")
    assert normalized.count(";") == 1
    assert WRITE_OR_DDL.search(normalized) is None


def test_hosted_sequence_audit_checks_all_sequence_privileges():
    sql = SEQUENCE_AUDIT_SQL.read_text(encoding="utf-8").lower()
    for role in ("anon", "authenticated", "service_role"):
        for privilege in ("usage", "select", "update"):
            assert (
                f"has_sequence_privilege('{role}'" in sql
                and f"'{privilege}')" in sql
            ), f"missing {privilege} sequence privilege audit for {role}"


def test_hosted_sequence_audit_is_scoped_to_public_sequences():
    sql = SEQUENCE_AUDIT_SQL.read_text(encoding="utf-8").lower()
    assert "n.nspname = 'public'" in sql
    assert "c.relkind = 's'" in sql
