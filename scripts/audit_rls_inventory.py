"""Fail-closed evaluator for an exported Supabase public-table RLS inventory.

Input is a JSON export with a "tables" array and a "runtime_role" object.
This tool is offline/read-only: it never connects to PostgreSQL or changes grants.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

BROWSER_ROLES = ("anon", "authenticated")
PRIVILEGES = ("select", "insert", "update", "delete")
RUNTIME_BOOLEAN_FIELDS = ("superuser", "bypass_rls", "can_login", "createdb", "createrole", "member_of_privileged_role")


def audit_inventory(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict) or not isinstance(payload.get("tables"), list):
        raise ValueError('Inventory must be an object containing a "tables" array.')

    findings: list[dict[str, str]] = []
    seen: set[str] = set()
    for row in payload["tables"]:
        if not isinstance(row, dict) or not isinstance(row.get("table_name"), str):
            raise ValueError("Every table entry must contain a table_name string.")
        name = row["table_name"]
        if not name or name in seen:
            raise ValueError(f"Empty or duplicate table_name: {name!r}")
        seen.add(name)
        if not isinstance(row.get("rls_enabled"), bool) or not isinstance(row.get("force_rls"), bool):
            raise ValueError(f"{name}: rls_enabled and force_rls must be booleans.")
        policy_count = row.get("policy_count")
        if not isinstance(policy_count, int) or isinstance(policy_count, bool) or policy_count < 0:
            raise ValueError(f"{name}: policy_count must be a non-negative integer.")

        if not row["rls_enabled"]:
            findings.append({"severity": "critical", "table": name, "code": "rls_disabled"})
        if not row["force_rls"]:
            findings.append({"severity": "warning", "table": name, "code": "force_rls_disabled"})
        if policy_count == 0:
            findings.append({"severity": "warning", "table": name, "code": "no_policies"})

        for role in BROWSER_ROLES:
            grants = row.get(f"{role}_privileges")
            if not isinstance(grants, dict) or any(
                not isinstance(grants.get(privilege), bool) for privilege in PRIVILEGES
            ):
                raise ValueError(f"{name}: {role}_privileges must define four boolean privileges.")
            for privilege in PRIVILEGES:
                if grants[privilege]:
                    findings.append({
                        "severity": "critical",
                        "table": name,
                        "code": f"{role}_{privilege}_grant",
                    })

    schema_privileges = payload.get("schema_privileges")
    if not isinstance(schema_privileges, dict) or any(
        not isinstance(schema_privileges.get(key), bool)
        for key in ("anon_create", "authenticated_create")
    ):
        raise ValueError('Inventory must define boolean anon_create and authenticated_create schema privileges.')
    for role in BROWSER_ROLES:
        if schema_privileges[f"{role}_create"]:
            findings.append({
                "severity": "critical",
                "table": "public schema",
                "code": f"{role}_schema_create_grant",
            })

    runtime = payload.get("runtime_role")
    if not isinstance(runtime, dict):
        raise ValueError('Inventory must contain a "runtime_role" object.')
    if runtime.get("exists") is not True:
        findings.append({"severity": "critical", "table": "*", "code": "runtime_role_missing"})
    else:
        for field in RUNTIME_BOOLEAN_FIELDS:
            if not isinstance(runtime.get(field), bool):
                raise ValueError(f"runtime_role.{field} must be a boolean when the role exists.")
        if runtime["superuser"]:
            findings.append({"severity": "critical", "table": "*", "code": "runtime_role_superuser"})
        if runtime["bypass_rls"]:
            findings.append({"severity": "critical", "table": "*", "code": "runtime_role_bypass_rls"})
        if not runtime["can_login"]:
            findings.append({"severity": "critical", "table": "*", "code": "runtime_role_cannot_login"})
        if runtime["createdb"]:
            findings.append({"severity": "critical", "table": "*", "code": "runtime_role_createdb"})
        if runtime["createrole"]:
            findings.append({"severity": "critical", "table": "*", "code": "runtime_role_createrole"})
        if runtime["member_of_privileged_role"]:
            findings.append({
                "severity": "critical",
                "table": "*",
                "code": "runtime_role_privileged_membership",
            })

    critical = sum(item["severity"] == "critical" for item in findings)
    warnings = sum(item["severity"] == "warning" for item in findings)
    return {
        "clean": critical == 0 and warnings == 0,
        "critical_findings": critical,
        "warning_findings": warnings,
        "table_count": len(seen),
        "findings": findings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory-json", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = audit_inventory(json.loads(args.inventory_json.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        print(json.dumps({"clean": False, "error": str(exc)}, indent=2), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result["clean"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
