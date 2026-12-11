from pathlib import Path

SQL_PATH = (
    Path(__file__).resolve().parents[2]
    / "scripts"
    / "finance_rls_staging_acceptance.sql"
)


def test_financial_acceptance_sql_reports_all_policy_commands():
    sql = SQL_PATH.read_text(encoding="utf-8")
    for operation in ("SELECT", "INSERT", "UPDATE", "DELETE"):
        assert f"('{operation}'" in sql
    assert "has_command_policy" in sql


def test_financial_acceptance_sql_checks_role_target_and_tenant_expression():
    sql = SQL_PATH.read_text(encoding="utf-8")
    assert "chikoro_api" in sql
    assert "targets_public_or_chikoro_api" in sql
    assert "mentions_school_scope_in_required_expression" in sql
    assert "school_id" in sql


def test_financial_acceptance_sql_warns_text_match_is_not_authorization_proof():
    sql = SQL_PATH.read_text(encoding="utf-8")
    assert "not a semantic authorization proof" in sql
    assert "two real school fixtures" in sql


def test_update_policy_diagnostic_uses_using_when_with_check_is_omitted():
    sql = SQL_PATH.read_text(encoding="utf-8")
    assert "WHEN 'INSERT' THEN COALESCE(policies.with_check_expression, '')" in sql
    assert "AND COALESCE(policies.with_check_expression, policies.using_expression, '')" in sql
