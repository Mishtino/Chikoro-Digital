"""Read-only preflight comparing repository Supabase migrations with an exported ledger.
This tool never connects to a database and never applies or changes migrations.
Pass JSON shaped as {"migrations": [{"version": "...", "name": "..."}]}.
Environment-specific baseline versions must be allowlisted, and restamped
versions must be explicitly mapped to their repository migration versions.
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


def discover_repository_migration_names(repository_root: Path) -> dict[str, str]:
    migration_dir = repository_root / "supabase" / "migrations"
    if not migration_dir.is_dir():
        raise FileNotFoundError(f"Migration directory not found: {migration_dir}")

    names: dict[str, str] = {}
    for path in sorted(migration_dir.glob("*.sql")):
        match = VERSION_RE.fullmatch(path.name)
        if not match:
            raise ValueError(f"Migration filename must start with a 14-digit version: {path.name}")
        names[match.group("version")] = path.stem[15:]
    return names


def audit_migration_ledger(
    repository_root: Path,
    applied_migrations: list[dict[str, Any] | str],
    allowed_baseline_versions: tuple[str, ...] | list[str] = (),
    version_aliases: dict[str, str] | None = None,
    require_migration_names: bool = False,
) -> dict[str, Any]:
    repository_versions = discover_repository_versions(repository_root)
    repository_names = discover_repository_migration_names(repository_root)
    applied_versions: list[str] = []
    applied_names: list[str | None] = []
    for migration in applied_migrations:
        if isinstance(migration, dict):
            value = migration.get("version")
            name = migration.get("name")
            applied_names.append(name if isinstance(name, str) and name.strip() else None)
        else:
            # Version-only entries remain a supported legacy input format;
            # there is no ledger name available to compare for those entries.
            value = migration
            applied_names.append(None if require_migration_names else "")
        applied_versions.append(_validated_version(value))

    baseline_versions = [_validated_version(version) for version in allowed_baseline_versions]
    duplicate_baselines = sorted(
        version for version, count in Counter(baseline_versions).items() if count > 1
    )
    if duplicate_baselines:
        raise ValueError("Duplicate baseline versions: " + ", ".join(duplicate_baselines))
    allowed = set(baseline_versions)
    aliases = {
        _validated_version(source): _validated_version(target)
        for source, target in (version_aliases or {}).items()
    }
    repository_set = set(repository_versions)

    # A canonical repository version must never be reclassified as an
    # environment baseline or redirected through an alias. Doing so could
    # make an applied migration disappear from the canonical comparison.
    baseline_collisions = sorted(allowed & repository_set)
    if baseline_collisions:
        raise ValueError(
            "Baseline versions cannot overlap repository migrations: "
            + ", ".join(baseline_collisions)
        )
    alias_source_collisions = sorted(set(aliases) & repository_set)
    if alias_source_collisions:
        raise ValueError(
            "Mapping sources cannot overlap repository migrations: "
            + ", ".join(alias_source_collisions)
        )
    if any(target not in repository_set for target in aliases.values()):
        raise ValueError("Every version mapping target must exist in repository migrations.")
    if set(aliases) & allowed:
        raise ValueError("A version cannot be both mapped and allowlisted as a baseline.")

    duplicate_applied = sorted(
        version for version, count in Counter(applied_versions).items() if count > 1
    )
    applied_set = set(applied_versions)
    unused_mappings = sorted(set(aliases) - applied_set)
    unknown_applied = sorted(applied_set - repository_set - allowed - set(aliases))
    canonical_applied = [
        aliases.get(version, version)
        for version in applied_versions
        if version not in allowed and (version in repository_set or version in aliases)
    ]
    duplicate_canonical = sorted(
        version for version, count in Counter(canonical_applied).items() if count > 1
    )
    pending_repository = sorted(repository_set - set(canonical_applied))
    out_of_order = canonical_applied != sorted(canonical_applied)
    migration_name_mismatches: list[dict[str, str]] = []
    missing_applied_migration_names: list[str] = []
    for applied_version, applied_name in zip(applied_versions, applied_names):
        # Strict mode requires identity metadata for every ledger row, including
        # environment-specific baselines that have no repository filename to compare.
        if applied_name is None:
            missing_applied_migration_names.append(applied_version)
            continue
        if applied_version in allowed:
            continue
        canonical_version = aliases.get(applied_version, applied_version)
        expected_name = repository_names.get(canonical_version)
        if expected_name is None or applied_name == "":
            continue
        if applied_name != expected_name:
            migration_name_mismatches.append({
                "applied_version": applied_version,
                "repository_version": canonical_version,
                "applied_name": applied_name,
                "repository_name": expected_name,
            })

    return {
        "clean": not (
            duplicate_applied
            or duplicate_canonical
            or unknown_applied
            or pending_repository
            or unused_mappings
            or out_of_order
            or migration_name_mismatches
            or missing_applied_migration_names
        ),
        "repository_versions": sorted(repository_versions),
        "applied_versions": applied_versions,
        "allowed_baseline_versions_applied": sorted(applied_set & allowed),
        "version_aliases_applied": {
            source: target for source, target in aliases.items() if source in applied_set
        },
        "duplicate_applied_versions": duplicate_applied,
        "duplicate_repository_targets": duplicate_canonical,
        "unknown_applied_versions": unknown_applied,
        "pending_repository_versions": pending_repository,
        "unused_version_mappings": unused_mappings,
        "migration_name_mismatches": migration_name_mismatches,
        "missing_applied_migration_names": sorted(missing_applied_migration_names),
        "applied_repository_order_is_monotonic": not out_of_order,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--ledger-json", type=Path, required=True)
    parser.add_argument(
        "--allow-baseline-version",
        action="append",
        default=[],
        help="Explicitly acknowledge an environment baseline absent from repository SQL files.",
    )
    parser.add_argument(
        "--require-migration-names",
        action="store_true",
        help="Fail when ledger entries omit migration names (recommended for release gates).",
    )
    parser.add_argument(
        "--map-version",
        action="append",
        default=[],
        metavar="APPLIED=REPOSITORY",
        help="Explicitly map an environment-restamped applied version to its repository version.",
    )
    args = parser.parse_args(argv)

    try:
        payload = json.loads(args.ledger_json.read_text(encoding="utf-8"))
        migrations = payload["migrations"] if isinstance(payload, dict) else payload
        if not isinstance(migrations, list):
            raise ValueError("Ledger JSON must contain a migrations array.")
        aliases: dict[str, str] = {}
        for item in args.map_version:
            if item.count("=") != 1:
                raise ValueError(f"Invalid --map-version value: {item!r}")
            source, target = item.split("=", 1)
            source, target = _validated_version(source), _validated_version(target)
            if source in aliases:
                raise ValueError(f"Duplicate mapping for applied version: {source}")
            aliases[source] = target
        result = audit_migration_ledger(
            args.repository_root,
            migrations,
            args.allow_baseline_version,
            aliases,
            require_migration_names=args.require_migration_names,
        )
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"clean": False, "error": str(exc)}, indent=2), file=sys.stderr)
        return 2

    print(json.dumps(result, indent=2))
    return 0 if result["clean"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
