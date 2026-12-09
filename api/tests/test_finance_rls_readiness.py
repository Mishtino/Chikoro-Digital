from app.finance_rls_readiness import (
    FINANCIAL_TABLES,
    evaluate_finance_rls_catalog,
    validate_staging_database_url,
)


def catalog_rows(*, policies=1, enabled=True, forced=True):
    return [
        {
            "table_name": table,
            "rls_enabled": enabled,
            "rls_forced": forced,
            "policy_count": policies,
        }
        for table in FINANCIAL_TABLES
    ]


def test_catalog_audit_never_claims_tenant_isolation():
    report = evaluate_finance_rls_catalog(
        catalog_rows(), allocation_has_student_id=True
    )

    assert report["ready"] is False
    assert report["tenant_scope_verified"] is False
    assert any("catalog-only audit" in item for item in report["blocking_findings"])


def test_caller_cannot_promote_catalog_result_with_boolean():
    import pytest

    with pytest.raises(TypeError):
        evaluate_finance_rls_catalog(
            catalog_rows(), allocation_has_student_id=True,
            tenant_scope_verified=True,
        )


def test_audit_blocks_when_any_financial_table_has_no_policy():
    rows = catalog_rows()
    rows[2]["policy_count"] = 0

    report = evaluate_finance_rls_catalog(rows, allocation_has_student_id=False)

    assert report["ready"] is False
    assert "No RLS policies exist on payment_allocations" in report["blocking_findings"]
    assert any("no student_id column" in warning for warning in report["warnings"])


def test_audit_blocks_when_rls_is_disabled():
    report = evaluate_finance_rls_catalog(
        catalog_rows(enabled=False), allocation_has_student_id=True
    )

    assert report["ready"] is False
    assert len(report["blocking_findings"]) == len(FINANCIAL_TABLES) + 1


def test_audit_warns_when_force_rls_is_not_enabled():
    report = evaluate_finance_rls_catalog(
        catalog_rows(forced=False), allocation_has_student_id=True
    )

    assert report["ready"] is False
    assert len(report["warnings"]) == len(FINANCIAL_TABLES)


def test_audit_blocks_missing_financial_table():
    rows = catalog_rows()[:-1]

    report = evaluate_finance_rls_catalog(rows, allocation_has_student_id=False)

    assert report["ready"] is False
    assert "Missing financial table: payment_allocations" in report["blocking_findings"]


def test_target_guard_requires_explicit_opt_in_and_exact_staging_host():
    valid = (
        "postgresql://audit_user:secret@"
        "db.ysshhqbemywakuahhazb.supabase.co:5432/postgres?sslmode=require"
    )
    validate_staging_database_url(valid, "yes")


def test_target_guard_rejects_missing_opt_in():
    valid = (
        "postgresql://audit_user:secret@"
        "db.ysshhqbemywakuahhazb.supabase.co:5432/postgres?sslmode=require"
    )

    try:
        validate_staging_database_url(valid, "")
    except ValueError as exc:
        assert "CHIKORO_STAGING_RLS_AUDIT=yes" in str(exc)
    else:
        raise AssertionError("Audit must require explicit staging opt-in")


def test_target_guard_rejects_production_or_unknown_database_host():
    production = (
        "postgresql://audit_user:secret@"
        "db.xivzduvqpuqbecskxaoj.supabase.co:5432/postgres?sslmode=require"
    )

    try:
        validate_staging_database_url(production, "yes")
    except ValueError as exc:
        assert "outside the designated Chikoro staging project" in str(exc)
    else:
        raise AssertionError("Audit must refuse production database hosts")


def test_target_guard_requires_tls():
    insecure = (
        "postgresql://audit_user:secret@"
        "db.ysshhqbemywakuahhazb.supabase.co:5432/postgres"
    )

    try:
        validate_staging_database_url(insecure, "yes")
    except ValueError as exc:
        assert "TLS" in str(exc)
    else:
        raise AssertionError("Audit must refuse non-TLS database URLs")


def test_runtime_role_rejects_bypassrls():
    from app.finance_rls_readiness import evaluate_runtime_role

    report = evaluate_runtime_role({
        "role_name": "service_role",
        "is_superuser": False,
        "bypass_rls": True,
        "can_login": True,
    })

    assert report["ready"] is False
    assert report["bypass_rls"] is True
    assert any("BYPASSRLS" in item for item in report["blocking_findings"])


def test_runtime_role_rejects_superuser():
    from app.finance_rls_readiness import evaluate_runtime_role

    report = evaluate_runtime_role({
        "role_name": "postgres",
        "is_superuser": True,
        "bypass_rls": False,
        "can_login": True,
    })

    assert report["ready"] is False
    assert any("SUPERUSER" in item for item in report["blocking_findings"])


def test_runtime_role_accepts_login_role_without_privilege_bypass():
    from app.finance_rls_readiness import evaluate_runtime_role

    report = evaluate_runtime_role({
        "role_name": "chikoro_api",
        "is_superuser": False,
        "bypass_rls": False,
        "can_login": True,
    })

    assert report["ready"] is True
    assert report["blocking_findings"] == []


def test_runtime_role_fails_closed_when_identity_is_missing():
    from app.finance_rls_readiness import evaluate_runtime_role

    report = evaluate_runtime_role({})

    assert report["ready"] is False
    assert report["role_name"] is None
    assert report["blocking_findings"]


def test_runtime_role_rejects_membership_in_bypassrls_role():
    from app.finance_rls_readiness import evaluate_privileged_role_memberships

    report = evaluate_privileged_role_memberships([{
        "role_name": "service_role",
        "is_superuser": False,
        "bypass_rls": True,
    }])

    assert report["ready"] is False
    assert any("BYPASSRLS" in item for item in report["blocking_findings"])


def test_runtime_role_rejects_membership_in_superuser_role():
    from app.finance_rls_readiness import evaluate_privileged_role_memberships

    report = evaluate_privileged_role_memberships([{
        "role_name": "postgres_admin",
        "is_superuser": True,
        "bypass_rls": False,
    }])

    assert report["ready"] is False
    assert any("SUPERUSER" in item for item in report["blocking_findings"])


def test_runtime_role_accepts_no_privileged_memberships():
    from app.finance_rls_readiness import evaluate_privileged_role_memberships

    report = evaluate_privileged_role_memberships([])

    assert report["ready"] is True
    assert report["privileged_memberships"] == []
    assert report["blocking_findings"] == []
