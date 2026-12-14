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


## Direct PostgreSQL catalog snapshot — 14 December 2026

A separate read-only catalog query was run against each confirmed project. It grouped every ordinary table in `public` with `relrowsecurity`, `relforcerowsecurity`, and the number of matching `pg_policies` entries.

### Results

- Staging returned **20 public ordinary tables**.
- Production returned **21 public ordinary tables**.
- Every returned table had RLS enabled.
- Every returned table had FORCE RLS disabled.
- `public.profiles` had one policy in each environment.
- Every other returned table had zero policies.

The table-set comparison found a material staging schema gap: **`public.paynow_attempts` exists in production but was not returned in the staging public-table catalog**. The staging migration ledger also has only the four shared identity/security migrations plus its staging baseline; production has the four shared migrations and no baseline entry.

This is a verified catalog difference, not merely a ledger-count difference. Before staging can serve as a financial migration rehearsal target, the team must determine whether the missing staging table is intentionally excluded, omitted from the baseline, or absent because a proposed migration has not been applied. Inspect the canonical migration and model history, then reconcile the staging schema using an approved, additive staging-only plan. Do not copy production data or assume that creating the table alone completes the rehearsal.

### Policy and authorization interpretation

The one-policy result is consistent with the design documents' warning that a non-BYPASSRLS runtime cannot yet serve the complete application. The current RLS-enabled/no-policy tables are default-deny for roles subject to RLS, but the Render service configuration still points at the existing application deployment and must not be presumed to use a no-bypass identity. The live Render environment-variable values were not read or exposed as part of this audit.

### Immediate staging blockers

1. Reconcile the missing `paynow_attempts` table against repository migrations and model definitions.
2. Explain the staging-only baseline and prove schema equivalence for the remaining 20 tables.
3. Design and test the route-specific policy set; do not add a blanket allow policy.
4. Create/validate a restricted candidate runtime identity only after the access matrix and separate staging authorization are complete.
5. Re-run the catalog snapshot and full API/negative-tenant tests after an approved staging rehearsal.

No DDL, data changes, role changes, grants, Auth settings, or deployment changes were performed for this catalog comparison.
