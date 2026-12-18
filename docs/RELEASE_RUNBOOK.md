# Chikoro Digital coordinated release runbook

**Status:** preparation only. This document does not trigger a deployment or authorize production database changes by itself.

## Current deployment topology

| Component | Current evidence | Release handling |
|---|---|---|
| Supabase PostgreSQL/Auth | Project `xivzduvqpuqbecskxaoj`; four canonical migrations are recorded as already applied | Verify migration ledger and backup/restore path; apply only reviewed forward migrations in the approved order. |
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


## Supabase live staging-readiness audit (5 November 2026)

Read-only verification against project `xivzduvqpuqbecskxaoj`:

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


## Same-student financial migration rehearsal evidence (18 December 2026)

The isolated PostgreSQL 17 rehearsal has now completed successfully on feature-branch commit
`a39c2efda8939530d587a125ffef64a4ed5b8f10`.

- Pull request: https://github.com/Mishtino/Chikoro-Digital/pull/200
- GitHub Actions: https://github.com/Mishtino/Chikoro-Digital/actions/runs/50290916070
- Jobs: `pytest`, `web-build`, and `admin-build` all completed with conclusion `success`.
- The PostgreSQL rehearsal exercises the base financial uniqueness proposal followed by the same-student guard, including cross-student/cross-school/orphan preflight rejection, preservation of financial snapshots on failed preflight, absence of partial guard DDL after failure, successful composite-FK creation, rejection of invalid future allocations, and exact persistence of a valid School Two allocation.
- The rehearsal explicitly targets the disposable loopback database `chikoro_rehearsal` on port `55433`; its separate empty-database opt-in remains required. The ordinary database guard defaults remain unchanged.

This is CI evidence from an isolated disposable PostgreSQL database, **not** evidence that either hosted Supabase project has received the migration. The live staging migration ledger still contains only its five baseline/identity migrations; production still contains its four canonical identity migrations. The same-student and financial uniqueness proposals remain unapplied in both hosted environments.

### Remaining staging gates

1. Reconcile the complete candidate migration chain against the staging baseline and inspect the exact forward/rollback plan.
2. Load representative, synthetic financial fixtures into an isolated staging rehearsal environment and verify invoice/payment/allocation value preservation and negative ownership cases.
3. Establish the actual FastAPI connection identity and prove the dedicated non-BYPASSRLS runtime role has only the required grants.
4. Validate transaction-scoped tenant context and cross-school denial under that real runtime identity.
5. Record post-migration constraints, RLS policies, grants, migration ledger, API integration results and rollback evidence before proposing any hosted staging execution.

No hosted migration, production DDL, role/grant change, production deployment or production data modification was performed for this rehearsal. A green CI run does not authorize those actions.
