# Chikoro Digital coordinated release runbook

**Status:** preparation only. This document does not trigger a deployment or authorize production database changes by itself.

## Current deployment topology

| Component | Current evidence | Release handling |
|---|---|---|
| Supabase PostgreSQL/Auth — production | Project `xivzduvqpuqbecskxaoj` (Chikoro Prod); four canonical identity migrations are recorded as applied | Production only. Verify migration ledger and backup/restore path; apply only reviewed forward migrations in the approved order. |
| Supabase PostgreSQL/Auth — staging | Project `ysshhqbemywakuahhazb` (Chikoro Digital Staging); five staging baseline/identity migrations are recorded as applied | Staging only. Reconcile candidate migrations against this ledger and rehearse with synthetic data before any separately authorized hosted execution. |
| FastAPI API | Render service `Chikoro-Digital`, service ID `srv-dbifhi49v7es739svs7g`, root `api`, production branch `main`, auto-deploy enabled | Deploy after compatible DB changes and environment readiness. Verify live commit and health/smoke tests. |
| Staff/student/parent web app | Vercel project linked to the same GitHub repository | Reconfirm production project ID, root directory, domains and production branch before release. |
| Vortex developer/admin portal | Separate Vercel project linked to the same repository | Reconfirm production project ID, root directory, domains and production branch before release. |
| Additional Vercel projects | Four Vercel projects are linked to this repository; their current root-directory mapping is recorded below | Do not assume every linked project should receive every frontend build. Map each project to its application and environment first. |
| Background worker | `worker/worker.py` is currently a placeholder; no production job-processing implementation has been verified | Do not deploy or grant database access to a worker until actual jobs, service configuration and permissions are ready. |
| Mobile apps | Current repository inventory reviewed here identifies the web portals; native iOS/Android release artifacts have not been verified | Treat App Store / Google Play publishing as a separate release stream once native or approved installable app packages exist. |

## Vercel project inventory and preview controls (5 November 2026)

The Vercel Git integration metadata and project records identify these four projects as linked to `Mishtino/Chikoro-Digital`:

| Project | Project ID | Root directory | Current project domains | Release interpretation |
|---|---|---|---|---|
| `chikoro-digital` | `prj_vwMXe7bbljJ7Cf2cVafchFxDwUez` | `admin` | `chikoro-digital.vercel.app`, `chikoro-digital-vortex-technologies.vercel.app` | Canonical admin-root candidate; domain aliases exist, but the inspected project record reports `live: false`. |
| `chikoro-digital-d9ge` | `prj_LECT319368Ee53Jg7flvGAQWnTB5` | `web` | `chikoro-digital-d9ge.vercel.app`, `chikoro-digital-d9ge-vortex-technologies.vercel.app`, `chikoro-digital-d9ge-git-main-vortex-technologies.vercel.app` | The only currently identified `web`-root project; candidate for the school/student/parent web portal. |
| `chikoro-digital-oydi` | `prj_CNLlvxGUYa0KlOOjSwWap6AFhCRd` | `admin` | `chikoro-digital-oydi-gray.vercel.app` | Duplicate `admin` root; preview deployment disable was requested and accepted by Vercel API; verify the setting in project settings before relying on it. |
| `chikoro-digital-uyds` | `prj_1mpTUujm1soFGkJhTUXDgWVv4whX` | `admin` | `chikoro-digital-uyds.vercel.app`, `chikoro-digital-uyds-vortex-technologies.vercel.app`, `chikoro-digital-uyds-git-main-vortex-technologies.vercel.app` | Duplicate `admin` root; preview deployment disable was requested and accepted by Vercel API; verify the setting in project settings before relying on it. |

All four project records reported `live: false` and their latest deployment state as `READY` with no production target. A READY preview is not proof of a production deployment. The team is on the Hobby plan. GitHub integration comments on this branch recorded both the daily deployment quota limit (`api-deployments-free-per-day`) and deployment flood limit (`api-deployments-flood`).

**Safe consolidation direction:** retain `chikoro-digital` for the `admin` root and `chikoro-digital-d9ge` for the `web` root. Before changing aliases, disconnecting integrations or deleting duplicates, verify external consumers and production dependencies. The operator approved disabling preview deployments on `oydi` and `uyds`; Vercel accepted both project-update requests. The project-detail readback does not expose the `previewDeploymentsDisabled` field, so verify that toggle directly in Vercel project settings before treating the restriction as confirmed. No domains, environment variables, integrations, production deployments or project deletions were changed.

## Latest branch validation (5 November 2026)\n\nCommit `87bb29288437e626875df1937d51c74703846847` has a completed GitHub Actions run (`42046022286`): `pytest`, `web-build` and `admin-build` all succeeded. The four Vercel project status contexts still report build-rate-limit failures. The PR remains open and draft; no reviews or review threads are recorded. This CI result validates the tested commit, but does not clear Vercel deployment or Supabase staging gates.\n\n## Required release sequence

1. **Freeze and identify the release**
   - Confirm the target commit and compare it with production `main`.
   - Confirm the release scope: API, staff web, Vortex portal, database migrations, worker (if implemented), and any mobile artifacts.
   - Check that no unrelated or experimental work is included.
2. **Pre-release verification**
   - Run the full GitHub Actions suite: API tests, web build, admin build.
   - Confirm Vercel build quota and required project environment variables.
   - Confirm Render environment variables, health endpoint, database connectivity and rollback connection.
   - Confirm Supabase backup/restore readiness and review all migration statements.
3. **Database phase**
   - Reconcile migration ledger with repository history.
   - Apply only approved, forward-only migrations in dependency order.
   - Verify constraints, policies, indexes, grants and migration ledger immediately after each migration.
   - Never deploy a schema change that the currently live API cannot tolerate.
4. **API phase**
   - Deploy the approved API commit to Render.
   - Verify the actual live deployment SHA, startup logs, health endpoint, auth resolution, tenant isolation, financial endpoints and webhook behavior.
   - If the runtime DB role changes, verify the live connection identity and RLS behavior before proceeding.
5. **Frontend phase**
   - Deploy the staff/student/parent web project and Vortex developer portal to their correct Vercel projects.
   - Deploy any other linked project only if its purpose and release scope are confirmed.
   - Verify each project's deployment SHA, domains, environment and API base URL.
6. **End-to-end smoke tests**
   - Sign in as a school owner, headmaster, bursar, teacher, student, parent and Vortex operator where test identities exist.
   - Verify school scoping, student/guardian linking, published results, fee status, manual payments, Paynow test checkout, webhook verification, receipt generation and audit logs.
   - Confirm cross-school and cross-student negative cases remain blocked.
7. **Closeout**
   - Record all deployment IDs, commit SHAs, migration versions, test outcomes and any known limitations.
   - Keep the previous API deployment/connection details available for rollback.
   - Do not mark the release complete until every in-scope component is verified.

## Production auto-deploy safety

Render auto-deploys from `main`. Do not push incomplete changes to `main`. Prepare and validate work on a feature branch, then coordinate the merge/release window so the database and API changes remain compatible. Render's preview services are currently disabled, so a feature branch does not create a Render preview deployment.

Vercel may create preview deployments for pull requests/branches. On 5 November 2026, the Vercel integration returned `Deployment rate limited — retry in 24 hours` for the four linked projects on this review branch. These were preview/status checks, not production releases. Preview-disable update requests were accepted for duplicate admin projects `oydi` and `uyds`, but the project-detail readback did not expose the setting; verify it in the Vercel dashboard. Recheck quota before the next preview or production release; do not repeatedly retry while rate-limited.

## Explicit non-goals until separately ready

- Do not apply the staging-only profile role or financial uniqueness proposals to production before staging validation and migration review.
- Do not change Render's database connection away from `postgres` until the no-BYPASSRLS role and tenant RLS policies pass staging tests.
- Do not enable platform owner bootstrap, staff invitations or secrets until the role migration and required environment settings are verified.
- Do not deploy the placeholder worker as a production processor.
- Do not claim App Store / Google Play availability until actual store builds are produced, tested and published.

## Release completion record

Fill this in during the actual release:

- Release commit:
- Supabase migration versions applied:
- Render deployment ID / commit:
- Vercel project → deployment ID / commit:
- Worker deployment (if in scope):
- Smoke test result:
- Rollback decision / notes:
- Release completed at:


## Supabase live production-readiness audit (5 November 2026)

Historical read-only verification against the **production** project `xivzduvqpuqbecskxaoj` (Chikoro Prod):

- PostgreSQL reports version `17.11`; the SQL inspection session is running as `postgres`.
- The live migration ledger contains exactly four applied migrations: `20261104074727`, `20261104082848`, `20261104082933`, and `20261104083032`. No proposed migration was applied during this audit.
- The Security Advisor reports 20 RLS-enabled public tables without policies and leaked-password protection disabled. The only current public policy is SELECT on `profiles` for the authenticated user's own `id`.
- The direct table-grant audit found only `authenticated SELECT` on `public.profiles`; no `anon` or `PUBLIC` table grants were returned. Therefore the 20 no-policy findings are not evidence of direct browser table access under current grants, but they remain a hard blocker for a future non-BYPASSRLS API role.
- Live role flags: `anon` and `authenticated` have no BYPASSRLS; `postgres` and `service_role` do. Do not switch Render to either built-in privileged role as a least-privilege fix.
- Performance Advisor reports 26 unindexed foreign keys and 18 unused-index candidates. Do not drop unused indexes without workload evidence; review FK indexes against query patterns and write overhead.
- Live constraints include invoice number, receipt number and student number uniqueness within a school. The proposed payment-reference uniqueness (`school_id, reference`) and payment-allocation pair uniqueness (`payment_id, invoice_id`) are not present in the live constraint inventory; their staging-only proposal remains unapplied.
- All inspected existing constraints were validated. Existing simple foreign keys do not uniformly encode same-school relationships; the proposed composite tenant foreign keys still require staging validation.
- No staging validation was performed in this pass. No production DDL, role, grant, Auth setting, or credential was changed.

**Release decision:** Supabase is not staging-ready for the least-privilege/RLS cutover. Do not apply the candidate migrations or switch Render's database identity. First provision/confirm an isolated staging database, restore representative test data, implement trusted transaction context and reviewed policies, then run API integration and negative cross-tenant tests under a dedicated `BYPASSRLS=false` role. Enable leaked-password protection through a reviewed Auth configuration change before production launch.

### Supabase platform changes to account for

- Supabase CLI v3 became the default on 2 November 2026. Its database commands now target the local stack by default; hosted changes require explicit remote targeting and confirmation. Pin CLI v2 or update every CI/deployment command deliberately before upgrading. Do not run a hosted migration command without an explicit remote target and approval. [Supabase CLI v3 breaking-change notice](https://supabase.com/changelog?types=breaking-change)
- Supabase plans to remove four legacy CBC-mode TLS 1.2 cipher suites from HTTP APIs on 10 November 2026 at the earliest. Current supported browsers and OSes should be unaffected, but check any old embedded clients or legacy TLS libraries used by schools. [TLS cipher deprecation notice](https://supabase.com/changelog/cbc-tls-ciphers-deprecated)

## Supabase live staging-readiness audit (18 December 2026)

Read-only verification against the **staging** project `ysshhqbemywakuahhazb` (Chikoro Digital Staging), PostgreSQL 17.12. This is a separate project from production `xivzduvqpuqbecskxaoj`.

The live staging migration ledger contains exactly five entries:

- `20261118061807` — `staging_baseline_schema_from_repo`
- `20261118061814` — `create_profiles_identity_foundation`
- `20261118061818` — `lock_down_public_data_api`
- `20261118061823` — `add_verified_guardian_link_foundation`
- `20261118061827` — `add_guardian_activation_fields`

The production project `xivzduvqpuqbecskxaoj` separately reports four migrations. Do not copy the production migration ledger into staging evidence or treat the two histories as interchangeable.

A fresh read-only PostgreSQL catalog query on staging (session user `postgres`) returned:

| Role | LOGIN | BYPASSRLS | CREATEDB | CREATEROLE |
|---|---:|---:|---:|---:|
| `postgres` | Yes | Yes | Yes | Yes |
| `service_role` | No | Yes | No | No |
| `authenticator` | Yes | No | No | No |
| `authenticated` | No | No | No | No |
| `anon` | No | No | No | No |
| `chikoro_app` | Absent | — | — | — |

The same inspection found 20 public tables with RLS enabled, 19 without policies, and one policy total (SELECT on `profiles`). Effective direct table-grant records showed `authenticated SELECT` on one table (`profiles`) and the privileged `service_role` with seven privilege types across all 20 tables: DELETE, INSERT, REFERENCES, SELECT, TRIGGER, TRUNCATE and UPDATE. No direct table grants were returned for `PUBLIC`, `anon` or `authenticator`. The absence of `chikoro_app` means no dedicated FastAPI runtime login role has yet been verified. These results do not establish which database role the live Render process currently uses.

Supabase's staging Security Advisor returned no warning-level issues in the latest check; that result does not replace the catalog and runtime-identity checks above. RLS enabled without an applicable policy is not proof of public exposure by itself, but it is insufficient evidence for a least-privilege API role. Do not route FastAPI through `postgres` or `service_role` as a workaround. Keep the hosted migration and runtime-role cutover blocked until a dedicated non-BYPASSRLS role, explicit grants, reviewed tenant policies, trusted transaction context and cross-tenant integration tests are separately approved and verified.

No roles, grants, policies, migrations, data, secrets, Auth settings or deployments were changed during this audit.
