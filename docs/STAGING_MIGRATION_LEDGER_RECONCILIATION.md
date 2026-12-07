# Staging migration ledger reconciliation

**Audit date:** 7 December 2026  
**Mode:** Read-only inspection of the connected Supabase staging migration ledger and repository files.

## Finding

The connected **Chikoro Digital Staging** project reports five applied migrations:

- `20261118061807` — `staging_baseline_schema_from_repo`
- `20261118061814` — `create_profiles_identity_foundation`
- `20261118061818` — `lock_down_public_data_api`
- `20261118061823` — `add_verified_guardian_link_foundation`
- `20261118061827` — `add_guardian_activation_fields`

The repository's canonical `supabase/migrations/` directory contains the four historical identity/API migrations, not the staging baseline. The baseline is an environment-specific staging bootstrap record and must not be silently copied into the canonical production migration chain or fabricated in another environment.

## Canonical migration identity

The four repository migration files corresponding to the historical identity/API chain are:

| Version | Migration |
|---|---|
| `20261104074727` | `create_profiles_identity_foundation` |
| `20261104082848` | `lock_down_public_data_api` |
| `20261104082933` | `add_verified_guardian_link_foundation` |
| `20261104083032` | `add_guardian_activation_fields` |

These repository filenames and the staging ledger versions are distinct identifiers in the currently recovered history. Do not infer that similarly named entries have identical SQL or checksums. Compare exact definitions before any reconciliation or replay.

## Required interpretation

- The four-file canonical-chain assertion in `api/tests/test_migration_quarantine.py` describes the recovered historical chain; it is not a complete assertion of every environment's ledger.
- Staging's fifth entry is a separate baseline event. Its name/version alone does not prove that its SQL definition, schema effects, or checksum match the intended repository baseline.
- Do not insert, delete, rename, or edit migration-history rows to make the two ledgers appear identical.
- Do not apply the financial or other proposed migrations as part of this reconciliation.

## Release gates

Before staging can be treated as a trustworthy migration rehearsal target:

1. Retrieve and preserve the exact SQL statement recorded for the staging baseline, where the platform exposes it.
2. Compare its resulting schema with the intended repository baseline and record any drift.
3. Verify the four canonical migration definitions against their exact live ledger definitions.
4. Keep environment-specific baseline history explicitly distinguished from the forward migration chain.
5. Run the populated financial migration rehearsal on a disposable PostgreSQL database, including failure rollback and complete row snapshots.
6. Obtain separately approved staging migration authorization before applying any proposed migration to hosted staging.

Production remains on HOLD. This record documents a read-only reconciliation; it does not authorize schema changes.
