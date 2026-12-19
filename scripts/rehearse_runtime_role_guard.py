"""Exercise the exact FastAPI database-role query against isolated local PostgreSQL.

This rehearsal creates disposable NOLOGIN roles and always removes them. It is
refused unless the explicit opt-in is set and DATABASE_URL passes the strict
loopback/port/database guard. It must never be pointed at hosted Supabase.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))
from app.db_role_guard import DATABASE_ROLE_CHECK_SQL, assert_least_privilege_database_role

sys.path.insert(0, str(Path(__file__).resolve().parent))
from local_db_guard import validate_database_url


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def main() -> None:
    url = os.environ.get("DATABASE_URL", "")
    allowed, reason = validate_database_url(url)
    if not allowed:
        raise RuntimeError(f"Unsafe runtime-role rehearsal target: {reason}")
    if os.environ.get("CHIKORO_REHEARSAL_RUNTIME_ROLE_GUARD") != "yes":
        raise RuntimeError("Explicit CHIKORO_REHEARSAL_RUNTIME_ROLE_GUARD=yes required")

    suffix = uuid4().hex[:12]
    names = {
        "bypass": f"guard_bypass_{suffix}",
        "super": f"guard_super_{suffix}",
        "middle": f"guard_middle_{suffix}",
        "runtime": f"guard_runtime_{suffix}",
        "clean": f"guard_clean_{suffix}",
    }

    with psycopg.connect(url, autocommit=True) as connection:
        try:
            connection.execute(
                sql.SQL("CREATE ROLE {} NOLOGIN NOSUPERUSER BYPASSRLS NOINHERIT").format(
                    sql.Identifier(names["bypass"])
                )
            )
            connection.execute(
                sql.SQL("CREATE ROLE {} NOLOGIN SUPERUSER NOBYPASSRLS NOINHERIT").format(
                    sql.Identifier(names["super"])
                )
            )
            for key in ("middle", "runtime", "clean"):
                connection.execute(
                    sql.SQL("CREATE ROLE {} NOLOGIN NOSUPERUSER NOBYPASSRLS NOINHERIT").format(
                        sql.Identifier(names[key])
                    )
                )

            # Two-hop membership, deliberately NOINHERIT: membership is still
            # relevant because SET ROLE can activate the inherited privilege.
            connection.execute(
                sql.SQL("GRANT {} TO {}").format(
                    sql.Identifier(names["bypass"]), sql.Identifier(names["middle"])
                )
            )
            connection.execute(
                sql.SQL("GRANT {} TO {}").format(
                    sql.Identifier(names["super"]), sql.Identifier(names["middle"])
                )
            )
            connection.execute(
                sql.SQL("GRANT {} TO {}").format(
                    sql.Identifier(names["middle"]), sql.Identifier(names["runtime"])
                )
            )

            def inspect_as(role_key: str):
                connection.execute(
                    sql.SQL("SET ROLE {}").format(sql.Identifier(names[role_key]))
                )
                try:
                    return connection.execute(DATABASE_ROLE_CHECK_SQL).fetchone()
                finally:
                    connection.execute("RESET ROLE")

            clean = inspect_as("clean")
            require(clean[0] == names["clean"], "Clean role was not the effective current_user")
            require(tuple(clean[1:]) == (False, False, False), "Clean role failed least-privilege query")
            assert_least_privilege_database_role(*clean)

            inherited = inspect_as("runtime")
            require(inherited[0] == names["runtime"], "Runtime role was not the effective current_user")
            require(tuple(inherited[1:]) == (False, False, True), "Transitive NOINHERIT membership was not detected")
            try:
                assert_least_privilege_database_role(*inherited)
            except RuntimeError as exc:
                require("belong to a superuser" in str(exc), "Wrong inherited-membership rejection")
            else:
                raise AssertionError("Runtime role with transitive privileged membership was accepted")

            bypass = inspect_as("bypass")
            require(tuple(bypass[1:3]) == (False, True), "Direct BYPASSRLS attribute was not detected")
            try:
                assert_least_privilege_database_role(*bypass)
            except RuntimeError as exc:
                require("BYPASSRLS" in str(exc), "Wrong BYPASSRLS rejection")
            else:
                raise AssertionError("Direct BYPASSRLS role was accepted")

            superuser = inspect_as("super")
            require(superuser[1] is True, "Direct superuser attribute was not detected")
            try:
                assert_least_privilege_database_role(*superuser)
            except RuntimeError as exc:
                require("superuser" in str(exc), "Wrong superuser rejection")
            else:
                raise AssertionError("Direct superuser role was accepted")

            print(
                "PASS: shared FastAPI query accepts clean role and rejects "
                "direct BYPASSRLS, direct superuser, and transitive NOINHERIT "
                "membership in both privileged role types"
            )
        finally:
            connection.execute("RESET ROLE")
            for granted, member in (
                ("bypass", "middle"),
                ("super", "middle"),
                ("middle", "runtime"),
            ):
                connection.execute(
                    sql.SQL("REVOKE {} FROM {}").format(
                        sql.Identifier(names[granted]), sql.Identifier(names[member])
                    )
                )
            for key in ("runtime", "middle", "clean", "bypass", "super"):
                connection.execute(
                    sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(names[key]))
                )


if __name__ == "__main__":
    main()
