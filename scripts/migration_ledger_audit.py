"""Read-only preflight comparing repository Supabase migrations with an exported ledger.

This tool never connects to a database and never applies or changes migrations.
Pass a JSON export shaped as {"migrations": [{"version": "...", "name": "..."}]}.
A staging-only baseline absent from the repository must be explicitly allowlisted.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

VERSION_RE = re.compile(r"^(?P<version>\d{14})_.+\.sql$")


def _validated_version(value: Any) -> str:
    version = str(value)
    if not re.fullmatch(r"\d{14}", version):
        raise ValueError(f"Invalid Supabase migration version: {value!r}")
    return version


def discover_repository_versions(repository_root: Path) -> list[str]:
    migration_dir = repository_root / "supabase" / "migrations"
    if not migration_dir.is_dir():
        raise FileNotFoundError(f"Migration directory not found: {migration_dir}")

    versions: list[str] = []
    for path in sorted(migration_dir.glob("*.sql")):
        match = VERSION_RE.fullmatch(path.name)
        if not match:
            raise ValueError(f"Migration filename must start with a 14-digit version: {path.name}")
        versions.append(match.group("version"))

    duplicates = sorted(version for version, count in Counter(versions).items() if count > 1)
    if duplicates:
        raise ValueError(f"Duplicate repository migration versions: {', '.join(duplicates)}")
    return versions


def audit_migration_ledger(
    repository_root: Path,
    applied_migrations: list[dict[str, Any] | str],
    allowed_baseline_versions: tuple[str, ...] | list[str] = (),
) -> dict[str, Any]:
    repository_versions = discover_repository_versions(repository_root)
    applied_versions: list[str] = []
    for migration in applied_migrations:
        value = migration.get("version") if isinstance(migration, dict) else migration
        applied_versions.append(_validated_version(value))

    allowed = {_validated_version(version) for version in allowed_baseline_versions}
    duplicate_applied = sorted(
        version for version, count in Counter(applied_versions).items() if count > 1
    )
    repository_set = set(repository_versions)
    applied_set = set(applied_versions)
    unknown_applied = sorted(applied_set - repository_set - allowed)
    pending_repository = sorted(repository_set - applied_set)
    out_of_order = applied_versions != sorted(applied_versions)

    return {
        "clean": not (
            duplicate_applied or unknown_applied or pending_repository or out_of_order
        ),
        "repository_versions": sorted(repository_versions),
        "applied_versions": applied_versions,
        "allowed_baseline_versions_applied": sorted(applied_set & allowed),
        "duplicate_applied_versions": duplicate_applied,
        "unknown_applied_versions": unknown_applied,
        "pending_repository_versions": pending_repository,
        "applied_order_is_monotonic": not out_of_order,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--ledger-json", type=Path, required=True)
    parser.add_argument(
        "--allow-baseline-version",
        action="append",
        default=[],
        help="Explicitly acknowledge a known environment baseline absent from repository SQL files.",
    )
    args = parser.parse_args(argv)

    try:
        payload = json.loads(args.ledger_json.read_text(encoding="utf-8"))
        migrations = payload["migrations"] if isinstance(payload, dict) else payload
        if not isinstance(migrations, list):
            raise ValueError("Ledger JSON must contain a migrations array.")
        result = audit_migration_ledger(
            args.repository_root, migrations, args.allow_baseline_version
        )
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"clean": False, "error": str(exc)}, indent=2), file=sys.stderr)
        return 2

    print(json.dumps(result, indent=2))
    return 0 if result["clean"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
