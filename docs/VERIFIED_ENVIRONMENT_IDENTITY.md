# Chikoro Digital — verified environment identity and release evidence

**Evidence captured:** 19 December 2026, 15:04 CAT (Africa/Harare)  
**Purpose:** prevent staging/production evidence from being attributed to the wrong Supabase project.  
**Authority:** this is a read-only snapshot of live provider records and PostgreSQL catalog queries. Re-run the checks before any migration or release decision.

## Critical correction to the coordinated release runbook

The deployment-topology row in `docs/RELEASE_RUNBOOK.md` currently identifies Supabase project `xivzduvqpuqbecskxaoj` and says four canonical migrations are applied, without identifying it as production. That project is **production**, not staging. Do not use that row as staging evidence.

The staging project is `ysshhqbemywakuahhazb`. The project identities below were verified using the live Supabase project records, and the migration versions were queried independently from each database.

## Supabase project identity

| Environment | Supabase project name | Project ref | PostgreSQL |
|---|---|---|---|
| Staging | Chikoro Digital Staging | `ysshhqbemywakuahhazb` | 17.12.0.000 |
| Production | Chikoro Prod | `xivzduvqpuqbecskxaoj` | 17.11.0.011 |

Both projects reported `ACTIVE_HEALTHY` in the provider API at the evidence time.

### Live migration ledger

**Staging — 5 recorded migrations**

- `20261118061807` — `staging_baseline_schema_from_repo`
- `20261118061814` — `create_profiles_identity_foundation`
- `20261118061818` — `lock_down_public_data_api`
- `20261118061823` — `add_verified_guardian_link_foundation`
- `20261118061827` — `add_guardian_activation_fields`

**Production — 4 recorded migrations**

- `20261104074727` — `create_profiles_identity_foundation`
- `20261104082848` — `lock_down_public_data_api`
- `20261104082933` — `add_verified_guardian_link_foundation`
- `20261104083032` — `add_guardian_activation_fields`

The counts are not evidence of schema equivalence. The staging-only baseline and timestamp differences must be reconciled against the complete canonical migration directory and actual schema before a staging rehearsal is approved. Never copy the staging baseline into production or treat migration-count equality as a release gate.

### Live PostgreSQL catalog snapshot

Read-only SQL was executed separately against each project. Both connections reported database `postgres` and login role `postgres`.

| Catalog check | Staging | Production |
|---|---:|---:|
| Public tables | 20 | 21 |
| Public tables with RLS enabled | 20 | 21 |
| Public tables with FORCE RLS | 0 | 0 |
| Public policies in public schema | 1 | 1 |
| `chikoro_runtime` exists | No | No |

RLS enabled is not proof of tenant isolation. The absence of FORCE RLS, the single public policy, and the missing dedicated runtime role are unresolved release blockers. Do not switch the application connection away from its current privileged role until a least-privilege role and the required policies have passed staging tests.

### Supabase security findings

- Staging Supabase Issues: no warning-level findings returned in this check.
- Production Supabase Issues: `auth_leaked_password_protection` warning — leaked-password protection is disabled.

A clean staging advisor result does not clear the tenant-isolation or migration-reconciliation gates.

## Hosting identity and environment separation

### Render API

- Service: `Chikoro-Digital`
- Service ID: `srv-dbifhi49v7es739svs7g`
- Repository: `Mishtino/Chikoro-Digital`
- Root directory: `api/`
- Production branch: `main`
- Auto-deploy: enabled on commit
- Preview services: disabled
- Health check: `/health`
- Public URL: https://chikoro-digital.onrender.com
- IP allowlist at evidence time: `0.0.0.0/0`
- Latest live deployment: `dep-dblvq13ls7hs73ev7pj0`
- Live commit: `18ee44a066d2f49371d5a16f6b9e75e6c4a0db02` (5 November 2026)

This is the production API service. No hosted staging Render API service was identified in the service inventory. A successful local/CI rehearsal is not a hosted staging deployment.

### Vercel projects

The repository's runbook inventory maps the canonical admin-root project to `chikoro-digital` (`admin/`) and the school/student/parent web-root project to `chikoro-digital-d9ge` (`web/`). The other two linked projects are duplicate admin-root projects and must not be assumed to be release targets.

The live deployment API returned the latest records for both canonical project IDs as **READY with target null** for commit `7d1d72c027acb5bb722231b5b162991f242047d2`. These are **preview deployments**, not production deployments.

- Admin project ID: `prj_vwMXe7bbljJ7Cf2cVafchFxDwUez`
- School web project ID: `prj_LECT319368Ee53Jg7flvGAQWnTB5`

A Vercel `READY` preview must never be reported as a production release. Verify production target, alias/domain, commit SHA, environment variables and smoke tests independently for each project.

## Release decision

**Production remains HOLD.** This document does not authorize a migration, role/grant change, merge, deployment, secret change or production-data operation.

Minimum outstanding gates include:

1. Reconcile the complete staging migration ledger and schema against canonical repository migrations.
2. Create and validate a dedicated least-privilege staging runtime identity, including inherited role membership and all elevated attributes.
3. Implement and test tenant-scoped RLS/policies and FORCE RLS where the approved access model requires it.
4. Prove cross-school read/write denial and pooled-connection tenant-context cleanup through the actual FastAPI database identity.
5. Complete the hosted staging financial migration rehearsal with reviewed rollback evidence.
6. Restrict Render ingress and verify the production Auth leaked-password protection setting.
7. Complete Paynow and classroom-provider authentication/authorization gates.
8. Verify production-target Vercel deployments, domains, environment mapping and end-to-end smoke tests during an explicitly approved coordinated release.

## Evidence links

- [Draft PR #2 — financial hardening](https://github.com/Mishtino/Chikoro-Digital/pull/2)
- [Draft PR #3 — virtual classroom](https://github.com/Mishtino/Chikoro-Digital/pull/3)
- [Supabase staging dashboard](https://supabase.com/dashboard/project/ysshhqbemywakuahhazb)
- [Supabase production dashboard](https://supabase.com/dashboard/project/xivzduvqpuqbecskxaoj)
- [Render production service](https://dashboard.render.com/web/srv-dbifhi49v7es739svs7g)
- [Vercel admin project](https://vercel.com/vortex-technologies/chikoro-digital)
- [Vercel school web project](https://vercel.com/vortex-technologies/chikoro-digital-d9ge)
