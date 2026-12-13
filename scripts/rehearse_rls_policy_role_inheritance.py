"""Verify PostgreSQL inherited-role RLS policy semantics on isolated CI PostgreSQL.

This creates only transaction-scoped fixture roles/schema/table and rolls them
back. It refuses any database target except the guarded local CI instance.
"""
from __future__ import annotations

import os
from uuid import uuid4

import psycopg
from psycopg import errors, sql

from local_db_guard import validate_database_url


def run() -> None:
    url = os.environ.get("DATABASE_URL", "")
    allowed, reason = validate_database_url(url)
    if not allowed:
        raise RuntimeError(f"Unsafe role-inheritance rehearsal target: {reason}")
    if os.environ.get("CHIKORO_REHEARSAL_ROLE_INHERITANCE") != "yes":
        raise RuntimeError("Explicit CHIKORO_REHEARSAL_ROLE_INHERITANCE=yes required")

    suffix = uuid4().hex
    parent = f"policy_parent_{suffix}"
    member = f"policy_member_{suffix}"
    schema = f"policy_scope_{suffix}"

    with psycopg.connect(url) as db:
        try:
            db.execute(sql.SQL("CREATE ROLE {} NOLOGIN NOSUPERUSER NOBYPASSRLS").format(sql.Identifier(parent)))
            db.execute(sql.SQL("CREATE ROLE {} NOLOGIN NOSUPERUSER NOBYPASSRLS INHERIT").format(sql.Identifier(member)))
            db.execute(sql.SQL("GRANT {} TO {}").format(sql.Identifier(parent), sql.Identifier(member)))
            db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            db.execute(sql.SQL("CREATE TABLE {}.records (id integer PRIMARY KEY, tenant_id integer NOT NULL)").format(sql.Identifier(schema)))
            db.execute(sql.SQL("INSERT INTO {}.records VALUES (1, 10), (2, 20)").format(sql.Identifier(schema)))
            db.execute(sql.SQL("ALTER TABLE {}.records ENABLE ROW LEVEL SECURITY").format(sql.Identifier(schema)))
            db.execute(sql.SQL("ALTER TABLE {}.records FORCE ROW LEVEL SECURITY").format(sql.Identifier(schema)))
            db.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(sql.Identifier(schema), sql.Identifier(parent)))
            db.execute(sql.SQL("GRANT SELECT ON {}.records TO {}").format(sql.Identifier(schema), sql.Identifier(parent)))
            db.execute(sql.SQL("CREATE POLICY tenant_read ON {}.records FOR SELECT TO {} USING (tenant_id = 10)").format(sql.Identifier(schema), sql.Identifier(parent)))

            db.execute(sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(member)))
            usage, membership = db.execute(
                "SELECT pg_has_role(current_user, %s, 'USAGE'), pg_has_role(current_user, %s, 'MEMBER')",
                (parent, parent),
            ).fetchone()
            assert usage is True and membership is True, (usage, membership)
            visible = db.execute(sql.SQL("SELECT id FROM {}.records ORDER BY id").format(sql.Identifier(schema))).fetchall()
            assert visible == [(1,)], f"Inherited policy did not restrict rows: {visible}"
            db.execute("RESET ROLE")

            # PostgreSQL 16+ stores INHERIT/SET options on each membership
            # edge. ALTER ROLE ... NOINHERIT changes only the default for new
            # memberships, so replace this edge explicitly while preserving
            # SET ROLE membership.
            db.execute(sql.SQL("REVOKE {} FROM {}").format(sql.Identifier(parent), sql.Identifier(member)))
            db.execute(
                sql.SQL("GRANT {} TO {} WITH INHERIT FALSE, SET TRUE").format(
                    sql.Identifier(parent), sql.Identifier(member)
                )
            )
            db.execute(sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(member)))
            usage, membership = db.execute(
                "SELECT pg_has_role(current_user, %s, 'USAGE'), pg_has_role(current_user, %s, 'MEMBER')",
                (parent, parent),
            ).fetchone()
            assert usage is False and membership is True, (usage, membership)
            try:
                db.execute(sql.SQL("SELECT id FROM {}.records").format(sql.Identifier(schema))).fetchall()
            except errors.InsufficientPrivilege:
                db.rollback()
            else:
                raise AssertionError("NOINHERIT member unexpectedly inherited SELECT and policy access")
        finally:
            # The connection context rolls back all fixture DDL, membership and
            # data, including the temporary roles and schema.
            db.rollback()

    print("PASS: PostgreSQL policy applies through INHERIT; NOINHERIT keeps MEMBER but removes USAGE and effective table access")


if __name__ == "__main__":
    run()
