# Supabase migration-ledger reconciliation

**Purpose:** compare a read-only Supabase migration-ledger export with the SQL migration filenames in this repository before any hosted migration is considered.

This is an evidence/preflight tool only. It does not connect to Supabase or PostgreSQL, change migration history, apply SQL, or authorize a migration.

## Current observed ledgers (19 December 2026)

The live Supabase project inventory identifies:

| Environment | Project ref | PostgreSQL | Applied records |
|---|---|---:|---:|
| Production | `xivzduvqpuqbecskxaoj` | 17.11 | 4 |
| Staging | `ysshhqbemywakuahhazb` | 17.12 | 5 |

Production records use the repository's four canonical versions:

- `20261104074727` — `create_profiles_identity_foundation`
- `20261104082848` — `lock_down_public_data_api`
- `20261104082933` — `add_verified_guardian_link_foundation`
- `20261104083032` — `add_guardian_activation_fields`

Staging records are environment-restamped:

- `20261118061807` — `staging_baseline_schema_from_repo`
- `20261118061814` — `create_profiles_identity_foundation`
- `20261118061818` — `lock_down_public_data_api`
- `20261118061823` — `add_verified_guardian_link_foundation`
- `20261118061827` — `add_guardian_activation_fields`

Do not infer equivalence from names alone. The explicit staging map below is a proposed reconciliation record that must be checked against migration SQL, schema state, backups and deployment history by the release reviewer. The extra baseline is not a repository SQL migration and must be acknowledged explicitly.

## Export the ledger

Use the read-only Supabase migration-list operation for the intended project and save its returned `migrations` array as JSON:

```json
{
  "migrations": [
    {"version": "20261118061807", "name": "staging_baseline_schema_from_repo"}
  ]
}
```

Include every record returned by the project, in the exact order returned. Do not edit the export to make the audit pass.

## Production comparison

With a production export at `/tmp/chikoro-production-ledger.json`:

```bash
python scripts/migration_ledger_audit.py \
  --ledger-json /tmp/chikoro-production-ledger.json
```

A clean result means the applied version sequence matches the repository's migration filenames. It does not prove the SQL was applied correctly or that the live schema is safe.

## Staging comparison

With the complete staging export at `/tmp/chikoro-staging-ledger.json`:

```bash
python scripts/migration_ledger_audit.py \
  --ledger-json /tmp/chikoro-staging-ledger.json \
  --allow-baseline-version 20261118061807 \
  --map-version 20261118061814=20261104074727 \
  --map-version 20261118061818=20261104082848 \
  --map-version 20261118061823=20261104082933 \
  --map-version 20261118061827=20261104083032
```

The command fails closed if an applied version is unknown, a repository migration is pending, versions are duplicated, a mapping is unused or ambiguous, or the canonical applied order is not monotonic.

## Required reviewer checks before accepting a clean staging result

1. Compare each mapped migration's SQL content and intended effect; version/name similarity alone is insufficient.
2. Confirm the baseline snapshot represents the intended schema and was captured from the reviewed repository state.
3. Inspect the live schema, constraints, indexes, grants, RLS and policies independently.
4. Confirm backup/restore readiness and a forward-only recovery plan.
5. Verify the actual FastAPI connection identity and its non-superuser, non-`BYPASSRLS` attributes.
6. Run financial and cross-school integration rehearsals under that exact identity.

A successful ledger comparison is only one release gate. It does not approve or trigger hosted staging or production migrations. Production remains on HOLD until all coordinated release gates are separately reviewed and approved.
