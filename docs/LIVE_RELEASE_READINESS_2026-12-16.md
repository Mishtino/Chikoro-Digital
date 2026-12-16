# Live release-readiness evidence — 16 December 2026

**Purpose:** record a read-only snapshot of the connected GitHub, Supabase, Render and Vercel state. This is evidence, not deployment authorization.

## GitHub

- PR #2 remains open and draft; head `work/migration-and-financial-hardening-20261105`, commit `37abbbcfc4c13d0136d68c373c357fb91d2a4337`, base `main`.
- PR #3 remains open and draft; head `work/virtual-classroom-design-20261110`, commit `25fc141629e5bca2ec9e4b7f17607c5d231eea21`, base is the financial-hardening branch.
- PR #171 remains open and draft; its proposed same-school student composite foreign keys are not merged.
- PR #172 remains open and draft; its finance API rehearsal fixture correction is not merged.
- PR #2 and #3 have no submitted reviews or inline review threads in the current review query.
- PR #172 head `2343cda96969ea9241339adf3d1382c5c8307ba7` has a completed successful Actions run: https://github.com/Mishtino/Chikoro-Digital/actions/runs/49879092468. API tests, identity PostgreSQL rehearsal, financial PostgreSQL 17 rehearsal, finance API/RLS rehearsal, tenant-context/RLS rehearsal, and both frontend builds passed.

## Supabase environments

The connected projects are explicitly identified; do not treat production as staging:

| Environment | Project ref | PostgreSQL | Applied migration count |
|---|---|---:|---:|
| Staging | `ysshhqbemywakuahhazb` | 17.12 | 5 |
| Production | `xivzduvqpuqbecskxaoj` | 17.11 | 4 |

A direct, read-only catalog query on 16 December 2026 returned:

| Check | Staging | Production |
|---|---:|---:|
| Public base tables | 20 | 21 |
| Public base tables with RLS enabled | 20 | 21 |
| Public RLS policies | 1 | 1 |
| `public.paynow_attempts` exists | No | Yes |

The migration ledgers differ: staging has `20261118061807_staging_baseline_schema_from_repo` in addition to the four identity/guardian migrations recorded in production. Do not manually insert migration-history rows or infer that ledger parity exists.

The Paynow table and migration-ledger differences are blockers for the financial staging rehearsal. The candidate migration must be reviewed against the live production definition and repository migration history before staging application. This snapshot does not authorize applying it.

RLS being enabled is not proof of tenant isolation. The one observed public policy is not sufficient evidence for the proposed non-BYPASSRLS API runtime. The runtime identity, grants, transaction-local tenant context, policy matrix and negative cross-school API tests remain release gates.

## Render production API

The live service record for `Chikoro-Digital` is:

- Service ID: `srv-dbifhi49v7es739svs7g`
- Repository: `Mishtino/Chikoro-Digital`
- Branch: `main`
- Root directory: `api/`
- Auto-deploy: enabled on commit
- Health path: `/health`
- Network allowlist: `0.0.0.0/0`
- Preview services: off

Because Render auto-deploys from `main`, do not push unapproved work to `main`. The unrestricted network allowlist remains a hardening item. No Render settings or deployment were changed during this audit.

## Vercel

Vercel returned READY preview deployments for PR #172 commit `2343cda96969ea9241339adf3d1382c5c8307ba7` in both the school and admin projects. These records have no production target and must not be described as production releases.

## Required next actions

1. Complete review of the production `paynow_attempts` definition and reconcile the staging baseline migration without fabricating ledger rows.
2. Rehearse the proposed financial migration against a disposable PostgreSQL 17 database, including preflight failures, idempotency and rollback.
3. Verify the candidate API database role has `BYPASSRLS = false`, no elevated role membership, and only the grants required by a completed route/SQL inventory.
4. Establish trusted transaction-local tenant context and test connection-pool reuse, commit/rollback boundaries and negative cross-school reads/writes.
5. Restrict Render network access through a separately reviewed settings change.
6. Resolve the production leaked-password-protection finding through a reviewed Auth configuration change.
7. Complete classroom provider authentication and join-token/callback security before classroom release.

## Safety decision

**Production remains HOLD.** This snapshot records observations only. No hosted migration, DDL, grant, role, Auth setting, production data, Render setting, merge, or production deployment was changed.
