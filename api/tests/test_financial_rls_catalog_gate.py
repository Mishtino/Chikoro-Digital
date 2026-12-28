"""Unit tests for the read-only hosted staging financial RLS gate."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "check_staging_financial_rls_catalog",
    ROOT / "scripts" / "check_staging_financial_rls_catalog.py",
)
GATE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GATE)

VALID_TEST_CA_CERT = """-----BEGIN CERTIFICATE-----
MIIDFTCCAf2gAwIBAgIUYiq0Q2abBFcAfrpxNAh9hWE6bLEwDQYJKoZIhvcNAQEL
BQAwGjEYMBYGA1UEAwwPQ2hpa29ybyBUZXN0IENBMB4XDTI2MTIyNzIxMDMxNVoX
DTM2MTIyNDIxMDMxNVowGjEYMBYGA1UEAwwPQ2hpa29ybyBUZXN0IENBMIIBIjAN
BgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAvYjbYjG4zUM4kxH+QTKbif+0/IBe
56Oy1VTYs3TX55oD3+/kdryiNpTJWaI5c9pg7VJ5d2nv4F36OAjdJ6KtBLkTJLTe
f2ruXVFnSVB0vfv4W19MUq7S54sYti16TdDpXTEeY3g2z3+Rdni4IzC0BnXIupwG
zjI/RmmasJRQnHrzdX+NJyZyTAGF3IREIpq3d2FX++In6XI0Ree9QqSdBBSn/WqS
Zfasq+pt/vMesOtqseeanAiL1rJwDWs7123VyuJS98QTvGU598DaMhdFUNZa1u8z
I4dCGB5D15FFnlsLHG/PmmT95q9PZiRGdATpgxCj/t7d2+5T1/RlJtTfXQIDAQAB
o1MwUTAdBgNVHQ4EFgQUcNt0pNz2FmSnWZPPvKX48oFjnbowHwYDVR0jBBgwFoAU
cNt0pNz2FmSnWZPPvKX48oFjnbowDwYDVR0TAQH/BAUwAwEB/zANBgkqhkiG9w0B
AQsFAAOCAQEAvKW4fJbRc45jWVVF58gZWHDCoiOJ3Jn+uqv95zmUg435ArRQnyhH
Y45M1rSMvJrd8wFHHWVlrFb4ReU28CVcVZcL2KsAgGRnqcrXxVdkvesz5u9+zoze
pdLjCVs0h8P56X6sdbE2T7+g46aCheqa+eJl9JcWUzmydruKxtRwTIY529sdiGHr
sf20JX7dSvv5aftORCMvRcqbrEWW0mJ2h/Oo9j8ynmn0udSU9GrHlTH3jP3nZNnc
5F7ZK8MV1dCG1jFEyJujOXpu3gnSUvpQ6kW8Xi07Rv2Y3tOftXmZYjNoJeyKGPiD
bQS8QFWY3CVwMH6NQB6UBwsLJUQbvaaYVg==
-----END CERTIFICATE-----"""


def healthy_rows():
    return [
        {
            "table_name": name,
            "rls_enabled": True,
            "force_rls": True,
            "policy_count": 2,
        }
        for name in GATE.REQUIRED_TABLES
    ]


def healthy_constraints():
    return [
        {
            "conname": name,
            "convalidated": True,
            "owning_table": expected["owning_table"],
            "referenced_table": expected["referenced_table"],
            "definition": expected["definition"],
        }
        for name, expected in GATE.REQUIRED_COMPOSITE_FKS.items()
    ]


def healthy_role():
    return {"bypass_rls": False, "superuser": False}

def healthy_unique_constraints():
    return [
        {"owning_table": table, "definition": definition}
        for table, definition in GATE.REQUIRED_COMPOSITE_UNIQUES.items()
    ]


def evaluate_catalog(*args, **kwargs):
    """Use a complete healthy uniqueness catalog unless a test overrides it."""
    kwargs.setdefault("unique_constraint_rows", healthy_unique_constraints())
    return GATE.evaluate_catalog(*args, **kwargs)


def test_catalog_gate_accepts_rls_runtime_role_and_validated_same_school_keys():
    assert evaluate_catalog(healthy_rows(), healthy_role(), healthy_constraints()) == []


def test_catalog_gate_fails_closed_when_any_financial_policy_is_missing():
    rows = healthy_rows()
    rows[2]["policy_count"] = 0
    blockers = evaluate_catalog(rows, healthy_role(), healthy_constraints())
    assert "public.payments: no RLS policies are defined" in blockers


def test_catalog_gate_requires_force_rls_on_every_financial_table():
    rows = healthy_rows()
    rows[0]["force_rls"] = False
    blockers = evaluate_catalog(rows, healthy_role(), healthy_constraints())
    assert "public.students: FORCE ROW LEVEL SECURITY is disabled" in blockers


def test_catalog_gate_rejects_missing_table_and_bypass_role():
    rows = [row for row in healthy_rows() if row["table_name"] != "receipts"]
    role = {"bypass_rls": True, "superuser": False}
    blockers = evaluate_catalog(rows, role, healthy_constraints())
    assert "public.receipts: table is missing" in blockers
    assert "role chikoro_runtime: BYPASSRLS is enabled" in blockers


def test_catalog_gate_rejects_superuser_runtime_role():
    role = {"bypass_rls": False, "superuser": True}
    blockers = evaluate_catalog(healthy_rows(), role, healthy_constraints())
    assert "role chikoro_runtime: SUPERUSER is enabled" in blockers


def test_catalog_gate_rejects_missing_runtime_role():
    blockers = evaluate_catalog(healthy_rows(), None, healthy_constraints())
    assert "role chikoro_runtime: role is missing" in blockers


def test_catalog_gate_rejects_missing_invoice_composite_foreign_key():
    rows = [row for row in healthy_constraints() if row["conname"] != "fk_invoice_student_school"]
    blockers = evaluate_catalog(healthy_rows(), healthy_role(), rows)
    assert "public constraint fk_invoice_student_school: missing" in blockers


def test_catalog_gate_rejects_unvalidated_payment_composite_foreign_key():
    rows = healthy_constraints()
    rows[1]["convalidated"] = False
    blockers = evaluate_catalog(healthy_rows(), healthy_role(), rows)
    assert "public constraint fk_payment_student_school: constraint is not validated" in blockers


def test_catalog_gate_accepts_schema_qualified_referenced_table_name():
    rows = healthy_constraints()
    rows[0]["definition"] = (
        "FOREIGN KEY (school_id, student_id) "
        "REFERENCES public.students(school_id, id)"
    )
    assert evaluate_catalog(healthy_rows(), healthy_role(), rows) == []


def test_catalog_gate_rejects_foreign_key_with_wrong_tenant_columns():
    rows = healthy_constraints()
    rows[0]["definition"] = "FOREIGN KEY (student_id) REFERENCES students(id)"
    blockers = evaluate_catalog(healthy_rows(), healthy_role(), rows)
    assert any(
        item.startswith("public constraint fk_invoice_student_school: definition is not")
        for item in blockers
    )


def test_catalog_gate_rejects_correctly_named_fk_attached_to_wrong_table():
    rows = healthy_constraints()
    rows[0]["owning_table"] = "public.payment_allocations"
    blockers = evaluate_catalog(healthy_rows(), healthy_role(), rows)
    assert (
        "public constraint fk_invoice_student_school: attached to "
        "public.payment_allocations, expected public.invoices"
    ) in blockers


def test_catalog_gate_rejects_fk_referencing_wrong_table():
    rows = healthy_constraints()
    rows[1]["referenced_table"] = "public.organizations"
    blockers = evaluate_catalog(healthy_rows(), healthy_role(), rows)
    assert (
        "public constraint fk_payment_student_school: references "
        "public.organizations, expected public.students"
    ) in blockers


def test_catalog_gate_rejects_fk_attached_outside_public_schema():
    rows = healthy_constraints()
    rows[0]["owning_table"] = "archive.invoices"
    blockers = evaluate_catalog(healthy_rows(), healthy_role(), rows)
    assert any(
        "attached to archive.invoices, expected public.invoices" in item
        for item in blockers
    )



def test_catalog_gate_selects_expected_owner_when_fk_name_is_reused():
    healthy = healthy_constraints()[0]
    unrelated = dict(healthy)
    unrelated["owning_table"] = "public.payment_allocations"
    unrelated["referenced_table"] = "public.organizations"

    for rows in ([healthy, unrelated], [unrelated, healthy]):
        assert evaluate_catalog(healthy_rows(), healthy_role(), rows + healthy_constraints()[1:]) == []


def test_catalog_gate_rejects_ambiguous_same_name_on_expected_owner():
    rows = healthy_constraints()
    duplicate = dict(rows[0])
    rows.append(duplicate)
    blockers = evaluate_catalog(healthy_rows(), healthy_role(), rows)
    assert (
        "public constraint fk_invoice_student_school: multiple constraints found "
        "on public.invoices"
    ) in blockers


def test_catalog_gate_rejects_direct_membership_in_supabase_service_role():
    membership = [{"role_name": "service_role", "superuser": False, "bypass_rls": True}]
    blockers = evaluate_catalog(
        healthy_rows(), healthy_role(), healthy_constraints(), membership
    )
    assert blockers == [
        "role chikoro_runtime: member of elevated role service_role"
    ]


def test_catalog_gate_rejects_transitive_membership_in_superuser_role():
    membership = [{"role_name": "postgres", "superuser": True, "bypass_rls": True}]
    blockers = evaluate_catalog(
        healthy_rows(), healthy_role(), healthy_constraints(), membership
    )
    assert blockers == [
        "role chikoro_runtime: member of elevated role postgres"
    ]


def test_catalog_gate_accepts_runtime_role_without_elevated_memberships():
    assert evaluate_catalog(
        healthy_rows(), healthy_role(), healthy_constraints(), []
    ) == []


def test_role_membership_query_walks_transitive_memberships():
    sql = str(GATE.ROLE_MEMBERSHIP_QUERY).lower()
    assert "with recursive role_closure" in sql
    assert "join pg_auth_members" in sql
    assert "not membership.roleid = any(closure.path)" in sql
    assert "granted.rolsuper" in sql
    assert "granted.rolbypassrls" in sql


def test_catalog_gate_rejects_missing_paynow_attempts_table():
    rows = [row for row in healthy_rows() if row["table_name"] != "paynow_attempts"]
    blockers = evaluate_catalog(rows, healthy_role(), healthy_constraints())
    assert "public.paynow_attempts: table is missing" in blockers

def test_catalog_gate_rejects_each_missing_financial_tenant_composite_foreign_key():
    for required_name in (
        "fk_allocation_payment_school",
        "fk_allocation_invoice_school",
        "fk_receipt_payment_school",
    ):
        rows = [
            row for row in healthy_constraints()
            if row["conname"] != required_name
        ]
        blockers = evaluate_catalog(healthy_rows(), healthy_role(), rows)
        assert f"public constraint {required_name}: missing" in blockers


def test_catalog_gate_rejects_allocation_or_receipt_fk_without_school_key():
    for required_name in (
        "fk_allocation_payment_school",
        "fk_allocation_invoice_school",
        "fk_receipt_payment_school",
    ):
        rows = healthy_constraints()
        target = next(row for row in rows if row["conname"] == required_name)
        target["definition"] = target["definition"].replace(
            "(school_id, ", "("
        ).replace("(school_id, id)", "(id)")
        blockers = evaluate_catalog(healthy_rows(), healthy_role(), rows)
        assert any(
            item.startswith(f"public constraint {required_name}: definition is not")
            for item in blockers
        )


def test_catalog_gate_fails_closed_when_unique_catalog_is_not_supplied():
    blockers = GATE.evaluate_catalog(
        healthy_rows(), healthy_role(), healthy_constraints()
    )
    assert (
        "financial catalog: referenced composite unique constraints were not inspected"
    ) in blockers


def test_catalog_gate_accepts_all_referenced_composite_unique_prerequisites():
    assert evaluate_catalog(
        healthy_rows(), healthy_role(), healthy_constraints(),
        unique_constraint_rows=healthy_unique_constraints(),
    ) == []


def test_catalog_gate_rejects_each_missing_referenced_composite_unique_prerequisite():
    for required_table, definition in GATE.REQUIRED_COMPOSITE_UNIQUES.items():
        rows = [
            row for row in healthy_unique_constraints()
            if row["owning_table"] != required_table
        ]
        blockers = evaluate_catalog(
            healthy_rows(), healthy_role(), healthy_constraints(),
            unique_constraint_rows=rows,
        )
        assert (
            f"{required_table}: required unique constraint {definition} is missing"
        ) in blockers


def test_catalog_gate_rejects_single_column_unique_instead_of_school_scoped_key():
    rows = healthy_unique_constraints()
    rows[0]["definition"] = "UNIQUE (id)"
    blockers = evaluate_catalog(
        healthy_rows(), healthy_role(), healthy_constraints(),
        unique_constraint_rows=rows,
    )
    assert (
        "public.students: required unique constraint UNIQUE (school_id, id) is missing"
    ) in blockers



def test_staging_engine_rejects_unapproved_project_ref(monkeypatch):
    monkeypatch.setenv("CHIKORO_STAGING_PROJECT_REF", "wrong-project")
    monkeypatch.setenv(
        "CHIKORO_STAGING_DATABASE_URL",
        "postgresql://user:pass@db.ysshhqbemywakuahhazb.supabase.co:5432/postgres",
    )
    try:
        GATE._staging_engine()
    except RuntimeError as exc:
        assert "approved staging project" in str(exc)
    else:
        raise AssertionError("unapproved project ref must be rejected")


def test_staging_engine_rejects_database_url_for_another_host(monkeypatch):
    monkeypatch.setenv("CHIKORO_STAGING_PROJECT_REF", GATE.STAGING_PROJECT_REF)
    monkeypatch.setenv(
        "CHIKORO_STAGING_DATABASE_URL",
        "postgresql://user:pass@db.xivzduvqpuqbecskxaoj.supabase.co:5432/postgres",
    )
    try:
        GATE._staging_engine()
    except RuntimeError as exc:
        assert "not the approved staging project" in str(exc)
    else:
        raise AssertionError("production host must be rejected")


def test_staging_engine_requires_ca_certificate_for_verified_tls(monkeypatch):
    monkeypatch.setenv("CHIKORO_STAGING_PROJECT_REF", GATE.STAGING_PROJECT_REF)
    monkeypatch.setenv(
        "CHIKORO_STAGING_DATABASE_URL",
        "postgresql://user:pass@db.ysshhqbemywakuahhazb.supabase.co:5432/postgres",
    )
    monkeypatch.delenv("CHIKORO_STAGING_CA_CERT", raising=False)
    try:
        GATE._staging_engine()
    except RuntimeError as exc:
        assert "CHIKORO_STAGING_CA_CERT is required" in str(exc)
    else:
        raise AssertionError("verified TLS must require a CA certificate")


def test_staging_engine_overrides_disabled_ssl_and_forces_verified_tls(monkeypatch, tmp_path):
    captured = {}
    sentinel = object()
    ca_file = tmp_path / "staging-ca.pem"
    ca_file.write_text(VALID_TEST_CA_CERT)

    def fake_create_engine(url, **kwargs):
        captured["url"] = url
        captured["kwargs"] = kwargs
        return sentinel

    monkeypatch.setenv("CHIKORO_STAGING_PROJECT_REF", GATE.STAGING_PROJECT_REF)
    monkeypatch.setenv(
        "CHIKORO_STAGING_DATABASE_URL",
        "postgresql://user:pass@db.ysshhqbemywakuahhazb.supabase.co:5432/postgres?sslmode=disable",
    )
    monkeypatch.setenv("CHIKORO_STAGING_CA_CERT", str(ca_file))
    monkeypatch.setattr(GATE, "create_engine", fake_create_engine)

    assert GATE._staging_engine() is sentinel
    assert captured["url"].host == GATE.STAGING_DB_HOST
    assert captured["url"].query["sslmode"] == "verify-full"
    assert captured["url"].query["sslrootcert"] == str(ca_file)
    assert captured["kwargs"]["connect_args"] == {
        "connect_timeout": 10,
        "options": (
            "-c default_transaction_read_only=on "
            "-c statement_timeout=15000 "
            "-c lock_timeout=5000 "
            "-c idle_in_transaction_session_timeout=10000"
        ),
    }
    assert captured["kwargs"]["pool_pre_ping"] is True
    assert captured["kwargs"]["pool_timeout"] == 10


def test_staging_engine_rejects_malformed_ca_certificate(monkeypatch, tmp_path):
    import ssl

    ca_file = tmp_path / "malformed-ca.pem"
    ca_file.write_text("not a PEM certificate")
    monkeypatch.setenv("CHIKORO_STAGING_PROJECT_REF", GATE.STAGING_PROJECT_REF)
    monkeypatch.setenv(
        "CHIKORO_STAGING_DATABASE_URL",
        "postgresql://user:pass@db.ysshhqbemywakuahhazb.supabase.co:5432/postgres",
    )
    monkeypatch.setenv("CHIKORO_STAGING_CA_CERT", str(ca_file))

    try:
        GATE._staging_engine()
    except RuntimeError as exc:
        assert "valid PEM CA certificate bundle" in str(exc)
    else:
        raise AssertionError("malformed CA bundle must be rejected")


def test_staging_engine_validates_ca_bundle_before_engine_creation(monkeypatch, tmp_path):
    ca_file = tmp_path / "staging-ca.pem"
    ca_file.write_text(VALID_TEST_CA_CERT)
    sentinel = object()
    monkeypatch.setenv("CHIKORO_STAGING_PROJECT_REF", GATE.STAGING_PROJECT_REF)
    monkeypatch.setenv(
        "CHIKORO_STAGING_DATABASE_URL",
        "postgresql://user:pass@db.ysshhqbemywakuahhazb.supabase.co:5432/postgres",
    )
    monkeypatch.setenv("CHIKORO_STAGING_CA_CERT", str(ca_file))
    monkeypatch.setattr(GATE, "create_engine", lambda *args, **kwargs: sentinel)

    # Do not mock ssl.create_default_context: the real parser must accept this PEM.
    assert GATE._staging_engine() is sentinel
