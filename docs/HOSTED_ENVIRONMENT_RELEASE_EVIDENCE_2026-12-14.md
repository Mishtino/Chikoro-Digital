# Hosted environment identity and migration evidence

**Observed:** 14 December 2026  
**Purpose:** Resolve ambiguity between the Chikoro staging and production Supabase targets before any hosted migration or credential cutover.

This is a read-only evidence record, not authorization to change either environment.

## Verified Supabase project identities

| Environment | Project name | Project ref | PostgreSQL |
|---|---|---|---|
| Staging | Chikoro Digital Staging | `ysshhqbemywakuahhazb` | 17.12.0.000 |
| Production | Chikoro Prod | `xivzduvqpuqbecskxaoj` | 17.11.0.011 |

Both projects returned `ACTIVE_HEALTHY` and are in `eu-central-1`. The names and refs were retrieved independently through the Supabase project-details API on 14 December 2026. Do not infer environment identity from a dashboard label or a similarly named unrelated project.

## Hosted migration ledgers

Read-only `list_migrations` results:

### Staging

| Version | Name |
|---|---|
| 20261118061807 | staging_baseline_schema_from_repo |
| 20261118061814 | create_profiles_identity_foundation |
| 20261118061818 | lock_down_public_data_api |
| 20261118061823 | add_verified_guardian_link_foundation |
| 20261118061827 | add_guardian_activation_fields |

### Production

| Version | Name |
|---|---|
| 20261104074727 | create_profiles_identity_foundation |
| 20261104082848 | lock_down_public_data_api |
| 20261104082933 | add_verified_guardian_link_foundation |
| 20261104083032 | add_guardian_activation_fields |

The staging-only baseline is a real ledger difference. It must not be copied into the canonical production migration directory or fabricated into production migration history. Ledger equality is not the acceptance criterion: schema equivalence and the intended environment-specific baseline must be reconciled explicitly.

## Security observations and interpretation

The read-only Security Issues query returned:

- Staging: security check complete, no warning-or-higher issue returned by that query.
- Production: leaked-password protection disabled (warning).

A clean staging advisor result does **not** prove that the API runtime is least-privileged or that financial row policies exist. Catalog-level policy, FORCE RLS, grants, role memberships, and runtime connection identity must be checked independently.

The current least-privilege design documents still identify these release prerequisites:

1. A complete route/query/model/sequence access matrix.
2. A dedicated runtime login with `rolsuper = false`, `rolbypassrls = false`, no elevated role memberships, and no object ownership.
3. Explicit policies for every required tenant and exceptional access path.
4. Verified JWT subject and school context set before profile resolution and re-applied after every new transaction.
5. Separate narrow handling for bootstrap, activation, Paynow webhook, and platform reconciliation.
6. Full API, negative cross-tenant, rollback, and connection-pool tests under the candidate runtime identity.
7. A rehearsed rollback and connection-string cutover plan.

The production leaked-password-protection warning requires a separately approved Auth configuration change. Do not change Auth settings as part of migration rehearsal.

## Required release evidence

Before any hosted staging migration:

- Confirm the exact target by project ref, name, and PostgreSQL version in the change record.
- Capture pre-migration schema, policies, grants, roles, migration ledger, and representative row counts.
- Compare staging schema with the repository's canonical migrations and explicitly account for the staging baseline.
- Run the migration only on the approved staging target after a separate authorization.
- Verify constraints, policies, FORCE RLS, role privileges, application happy paths, negative tenant cases, and rollback.
- Record post-migration evidence and compare it with the pre-migration snapshot.

Before production:

- Complete the same rehearsal on staging.
- Obtain explicit release authorization.
- Use a coordinated backward-compatible database/API/frontend release plan.
- Verify the deployed Render and every Vercel production commit after release.

## Safety boundary

This document records read-only observations. No migrations, SQL writes, role/grant changes, Auth settings, secrets, production data, Render configuration, or deployments were changed while collecting this evidence. Production remains on HOLD.
