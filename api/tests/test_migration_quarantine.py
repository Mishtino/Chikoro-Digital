"""Keep proposed migrations quarantined until staging and release approval.

These checks are static safety gates, not a substitute for running SQL against
an isolated PostgreSQL staging clone.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CANONICAL = ROOT / "supabase" / "migrations"
PROPOSED = ROOT / "supabase" / "proposed_migrations"

EXPECTED_APPLIED = {
    "20261104074727_create_profiles_identity_foundation.sql",
    "20261104082848_lock_down_public_data_api.sql",
    "20261104082933_add_verified_guardian_link_foundation.sql",
    "20261104083032_add_guardian_activation_fields.sql",
}
STAGING_PROPOSALS = {
    "20261105_add_attendance_registers.sql",
    "20261105_add_class_teacher_assignments.sql",
    "20261105_add_financial_uniqueness_backstops.sql",
    "20261105_add_homework_assignments.sql",
    "20261105_add_parent_teacher_messaging.sql",
    "20261105_add_profiles_platform_role_allowlist.sql",
    "20261105_add_timetable_entries.sql",
}


def test_canonical_migration_chain_has_only_reconciled_live_history():
    assert {p.name for p in CANONICAL.glob("*.sql")} == EXPECTED_APPLIED


def test_staging_proposals_are_not_in_canonical_chain():
    assert STAGING_PROPOSALS <= {p.name for p in PROPOSED.glob("*.sql")}
    assert not STAGING_PROPOSALS.intersection({p.name for p in CANONICAL.glob("*.sql")})


def test_staging_proposals_have_explicit_transaction_boundaries():
    for name in sorted(STAGING_PROPOSALS):
        sql = (PROPOSED / name).read_text(encoding="utf-8")
        statements = [
            line.strip().upper()
            for line in sql.splitlines()
            if line.strip() and not line.lstrip().startswith("--")
        ]
        assert statements[0] == "BEGIN;", name
        assert statements[-1] == "COMMIT;", name


def test_financial_migration_rejects_cross_student_allocations():
    sql = (PROPOSED / "20261105_add_financial_uniqueness_backstops.sql").read_text(
        encoding="utf-8"
    ).lower()
    assert "join public.payments p on p.id = pa.payment_id" in sql
    assert "join public.invoices i on i.id = pa.invoice_id" in sql
    assert "pa.school_id <> p.school_id" in sql
    assert "pa.school_id <> i.school_id" in sql
    assert "p.student_id <> i.student_id" in sql
    assert "raise exception 'cross-school or cross-student payment allocations exist" in sql


def test_financial_rehearsal_empty_database_guard_includes_sequences():
    script = (ROOT / "scripts" / "rehearse_financial_migration.py").read_text(
        encoding="utf-8"
    )
    assert "c.relkind IN ('r', 'p', 'v', 'm', 'f', 'S')" in script
    assert "Refusing rehearsal: public schema is not empty" in script



def test_every_new_proposed_table_enables_rls_and_revokes_browser_roles():
    import re

    for migration in sorted(PROPOSED.glob("*.sql")):
        sql = migration.read_text(encoding="utf-8")
        created = {
            name.lower()
            for name in re.findall(
                r"CREATE\s+TABLE(?:\s+IF\s+NOT\s+EXISTS)?\s+(?:public\.)?([a-z_][a-z0-9_]*)",
                sql,
                flags=re.IGNORECASE,
            )
        }
        if not created:
            continue

        enabled = {
            name.lower()
            for name in re.findall(
                r"ALTER\s+TABLE\s+(?:public\.)?([a-z_][a-z0-9_]*)\s+ENABLE\s+ROW\s+LEVEL\s+SECURITY",
                sql,
                flags=re.IGNORECASE,
            )
        }
        assert created <= enabled, (
            f"{migration.name}: tables missing ENABLE ROW LEVEL SECURITY: "
            f"{sorted(created - enabled)}"
        )

        revoked_tables = set()
        for statement in re.findall(
            r"REVOKE\s+ALL(?:\s+PRIVILEGES)?\s+ON\s+(?:TABLE\s+)?(.*?)\s+FROM\s+anon\s*,\s*authenticated;",
            sql,
            flags=re.IGNORECASE | re.DOTALL,
        ):
            revoked_tables.update(
                name.lower()
                for name in re.findall(
                    r"(?:public\.)?([a-z_][a-z0-9_]*)",
                    statement,
                    flags=re.IGNORECASE,
                )
            )
        assert created <= revoked_tables, (
            f"{migration.name}: tables missing browser-role privilege revocation: "
            f"{sorted(created - revoked_tables)}"
        )



def _created_tables_granted_to_browser_roles(sql: str) -> set[str]:
    """Return newly-created tables re-granted to anon, authenticated, or PUBLIC."""
    import re

    created = {
        name.lower()
        for name in re.findall(
            r"CREATE\s+TABLE(?:\s+IF\s+NOT\s+EXISTS)?\s+(?:public\.)?([a-z_][a-z0-9_]*)",
            sql,
            flags=re.IGNORECASE,
        )
    }
    exposed = set()
    for objects, grantees in re.findall(
        r"GRANT\s+.+?\s+ON\s+(?:TABLE\s+)?(.*?)\s+TO\s+([^;]+);",
        sql,
        flags=re.IGNORECASE | re.DOTALL,
    ):
        granted_tables = {
            name.lower()
            for name in re.findall(
                r"(?:public\.)?([a-z_][a-z0-9_]*)",
                objects,
                flags=re.IGNORECASE,
            )
        }
        browser_grant = re.search(
            r"\b(?:anon|authenticated|public)\b", grantees, flags=re.IGNORECASE
        )
        if not browser_grant:
            continue
        # PostgreSQL's ALL TABLES grant applies to every table in the schema,
        # including tables created earlier in this same proposed migration.
        if re.search(
            r"\bALL\s+TABLES\s+IN\s+SCHEMA\s+public\b",
            objects,
            flags=re.IGNORECASE,
        ):
            exposed.update(created)
        else:
            exposed.update(created & granted_tables)
    # Default privileges can silently grant access to tables created later
    # in the same migration (or by subsequent migrations). Global defaults and
    # defaults scoped to public both affect newly-created public tables.
    for statement in re.findall(
        r"ALTER\s+DEFAULT\s+PRIVILEGES\b[^;]*;",
        sql,
        flags=re.IGNORECASE | re.DOTALL,
    ):
        schema_match = re.search(
            r"\bIN\s+SCHEMA\s+([a-z_][a-z0-9_]*)",
            statement,
            flags=re.IGNORECASE,
        )
        if schema_match and schema_match.group(1).lower() != "public":
            continue
        grantee_match = re.search(
            r"\bTO\s+([^;]+)$", statement.rstrip(";").strip(),
            flags=re.IGNORECASE | re.DOTALL,
        )
        # Default table privileges affect newly-created relations; function and
        # sequence defaults do not grant table access and must not block review.
        table_default_grant = re.search(
            r"\\bON\\s+TABLES\\b", statement, flags=re.IGNORECASE
        )
        if table_default_grant and grantee_match and re.search(
            r"\\b(?:anon|authenticated|public)\\b",
            grantee_match.group(1),
            flags=re.IGNORECASE,
        ):
            exposed.update(created)

    return exposed


def test_proposed_tables_are_not_regranted_to_browser_roles():
    for migration in sorted(PROPOSED.glob("*.sql")):
        exposed = _created_tables_granted_to_browser_roles(
            migration.read_text(encoding="utf-8")
        )
        assert not exposed, (
            f"{migration.name}: proposed tables must not be re-granted "
            f"to browser roles: {sorted(exposed)}"
        )


def test_browser_grant_scanner_rejects_public_role_grants():
    """The same scanner used on real proposals must detect inherited PUBLIC access."""
    sql = """
    CREATE TABLE public.school_messages (id uuid primary key);
    REVOKE ALL ON TABLE public.school_messages FROM anon, authenticated;
    GRANT SELECT ON TABLE public.school_messages TO PUBLIC;
    """
    assert _created_tables_granted_to_browser_roles(sql) == {"school_messages"}


def test_browser_grant_scanner_rejects_public_all_tables_grants():
    """A schema-wide PUBLIC grant exposes every newly-created table in that schema."""
    sql = """
    CREATE TABLE public.school_messages (id uuid primary key);
    CREATE TABLE public.school_announcements (id uuid primary key);
    REVOKE ALL ON TABLE public.school_messages, public.school_announcements
        FROM anon, authenticated;
    GRANT SELECT ON ALL TABLES IN SCHEMA public TO PUBLIC;
    """
    assert _created_tables_granted_to_browser_roles(sql) == {
        "school_messages",
        "school_announcements",
    }



def test_browser_grant_scanner_rejects_public_default_table_privileges():
    """Default privileges must not expose public tables created by a proposal."""
    sql = """
    CREATE TABLE public.school_messages (id uuid primary key);
    ALTER DEFAULT PRIVILEGES IN SCHEMA public
        GRANT SELECT ON TABLES TO PUBLIC;
    """
    assert _created_tables_granted_to_browser_roles(sql) == {"school_messages"}


def test_browser_grant_scanner_ignores_other_schema_default_privileges():
    """Defaults scoped to a different schema do not grant on new public tables."""
    sql = """
    CREATE TABLE public.school_messages (id uuid primary key);
    ALTER DEFAULT PRIVILEGES IN SCHEMA private
        GRANT SELECT ON TABLES TO PUBLIC;
    """
    assert _created_tables_granted_to_browser_roles(sql) == set()


def test_browser_grant_scanner_ignores_non_table_default_privileges():
    """PUBLIC function/sequence defaults do not grant access to created tables."""
    sql = """
    CREATE TABLE public.school_messages (id uuid primary key);
    ALTER DEFAULT PRIVILEGES IN SCHEMA public
        GRANT EXECUTE ON FUNCTIONS TO PUBLIC;
    ALTER DEFAULT PRIVILEGES IN SCHEMA public
        GRANT USAGE ON SEQUENCES TO authenticated;
    """
    assert _created_tables_granted_to_browser_roles(sql) == set()



def test_browser_grant_scanner_rejects_global_authenticated_default_privileges():
    """Global defaults also apply to new tables created by the migration role."""
    sql = """
    CREATE TABLE public.school_messages (id uuid primary key);
    ALTER DEFAULT PRIVILEGES GRANT SELECT ON TABLES TO authenticated;
    """
    assert _created_tables_granted_to_browser_roles(sql) == {"school_messages"}
