# Chikoro Digital RLS policy design — staging proposal

**Status:** design proposal only. No live policies, grants, roles or database objects were changed.  
**Reviewed:** 5 November 2026  
**Branch:** work/migration-and-financial-hardening-20261105

## Why a policy design is needed

The live database has RLS enabled on all 21 public base tables, but the only policy currently present is the authenticated user's own-profile SELECT policy on public.profiles. The other 20 public tables have no policies. The Render API currently uses postgres with BYPASSRLS = true, so its SQL bypasses those policies.

A non-bypass API role cannot be switched in until the application has a reliable tenant context and every required route has a matching policy. Simply enabling RLS or adding a broad allow-all policy would either break the application or remove the security benefit.

## Proposed request context

After verifying the Supabase access token and resolving the trusted public.profiles / public.users mapping, the API should attach these server-derived values to its SQLAlchemy Session:

- app.auth_user_id: verified Supabase Auth UUID.
- app.local_user_id: local public.users.id.
- app.school_id: resolved school ID, empty for Vortex platform staff.
- app.role: trusted profile role, never a value copied from request JSON or user-editable metadata.
- app.is_platform_admin: true only for the verified Vortex platform administrator identity.
- app.request_kind: a narrow server-selected request category for exceptional flows such as activation or provider callbacks.

Use parameterized set_config(..., true) to set transaction-local values. Reapply them at every SQLAlchemy transaction begin because application routes commit multiple times in a request. Ensure exception/rollback/connection-pool paths cannot leak one request's context into another. The request context must be set only by trusted server code after token verification.

**Important limitation:** custom PostgreSQL settings are not cryptographically protected from arbitrary SQL executed as the same database role. RLS context is a valuable defense against accidental unscoped queries and application bugs, but it does not replace parameterized SQL, input validation, safe query construction, or application authorization. Do not claim this mechanism alone defeats SQL injection.

## Proposed table policy matrix

This is a starting policy map, not executable SQL. Exact read/write operations must be reconciled with DB_ACCESS_MATRIX.md before implementation.

| Table | Tenant key / relationship | Proposed policy boundary |
|---|---|---|
| schools | id | School users may read their own school; only verified Vortex platform admin may create/update/suspend schools; platform support may read directory data only. |
| users | school_id, id | School admins may read users in their school; users may read their own minimum profile; platform staff may read only the platform staff directory; no cross-school user access. |
| profiles | id, local_user_id, school_id | Preserve authenticated own-profile SELECT; trusted activation/bootstrap/staff lifecycle paths get narrowly scoped writes; school users cannot enumerate unrelated Auth identities. |
| students | school_id, portal_user_id | School staff only within their school; student portal reads only its unique linked active learner; parent access must be mediated by verified active guardian link. |
| contacts | school_id, student_id | School staff only within school; parent sees only linked contact/learner context; activation path may find only the matching email/PIN record and must rate-limit. |
| guardian_links | school_id, profile_id, contact_id | A parent sees only its own verified active links; school staff manage only links in their school; no direct client-controlled link creation. |
| terms | school_id | School staff read/write own school; student/parent portal reads only terms associated with published results or relevant fee records. |
| fee_items | school_id | School staff only within school; student/parent read only the fee details needed for their own fee status. |
| fee_structures | school_id, term_id | School staff only within school; portal access only through scoped invoice/fee endpoints. |
| fee_structure_items | school_id, fee_structure_id | Enforce school scope and verify the parent structure belongs to the same school. |
| invoices | school_id, student_id | School bursar/admin within school; student only own invoices; parent only invoices for a verified linked learner. |
| invoice_lines | school_id, invoice_id | Same visibility as parent invoice; require the referenced invoice to match school and student context. |
| payments | school_id, student_id | School bursar/admin within school; student/parent only own/verified linked learner payment summaries; platform access only by explicit billing permissions if later implemented. |
| payment_allocations | school_id, payment_id, invoice_id | Enforce same-school payment and invoice relationships; no client-side direct writes; preserve cross-student allocation checks. |
| receipts | school_id, payment_id | School staff within school; student/parent only receipts for own/verified linked learner; enforce referenced payment tenant. |
| paynow_attempts | school_id, student_id, invoice_id | School staff within school; student/parent only own checkout attempts; provider callback/reconciliation need a separate, narrowly scoped server-only path. |
| subjects | school_id | School staff within school; portal read only when required to display published results for linked learner. |
| assessments | school_id, subject_id, term_id | School staff within school; portal reads only assessments with published marks for linked learner. |
| marks | school_id, student_id, assessment_id | Teachers/admin within school for authorized write workflows; student/parent only published marks for own/verified linked learner. |
| audit_logs | school_id, actor_user_id | School admins see own school audit entries; Vortex auditor/admin only through explicit audit permission; inserts server-side only; no ordinary updates/deletes. |
| notifications | school_id | School-scoped notification visibility; only trusted server components create/update delivery state; worker gets a separate narrow role if implemented. |

## Exceptional flows requiring separate treatment

1. **Supabase Auth user creation trigger:** auth.users INSERT fires private.handle_new_auth_user(), a SECURITY DEFINER trigger function owned by postgres that inserts a pending public.profiles row. Keep this trigger's owner and private schema access separate from the runtime role. Do not grant the API execute or private schema privileges.
2. **Student/parent activation:** these endpoints verify a bearer token and look up auth.users before a school link is resolved. They need a deliberately designed identity lookup path and must not gain broad access to auth.users.
3. **Paynow webhook:** callback requests are provider-originated and do not carry a Supabase user JWT. The current endpoint locates a stored attempt using a merchant reference, then verifies provider response hash and polls Paynow. Design a separate restricted callback path or carefully bounded lookup so an unauthenticated caller cannot read attempts or mutate arbitrary tenant records.
4. **Paynow reconciliation:** the owner-only job scans attempts across schools. It needs an explicit platform/system permission, not a generic tenant bypass.
5. **Vortex platform staff:** Vortex admin/support/auditor roles are tenant-free and must not inherit school-user access. Their cross-school access must be limited by exact platform permissions.
6. **Bootstrap:** first-owner bootstrap is a one-time controlled operation and should not become a standing unrestricted global database policy.

## Transaction lifecycle requirements

- Set context after verified principal resolution and before protected application queries.
- Ensure the context is reapplied after every commit begins a new transaction.
- Handle endpoints that verify a token manually instead of using get_supabase_principal.
- Use explicit request-kind allowlists for webhooks and activation; never let request bodies select a privileged context.
- Clear or invalidate Session context before returning the connection to the pool; verify this behavior under exceptions and rollback.
- Add tests proving a request with school A context cannot see or mutate school B rows, even after commit/rollback boundaries.

## Staging implementation gates

- [ ] Finalize CRUD/sequence matrix for every route and raw SQL statement.
- [ ] Design and peer-review helper expressions and policy SQL.
- [ ] Build staging clone with representative school, user, guardian, student, invoice, payment, result and audit data.
- [ ] Implement transaction context in a feature branch and prove it survives multiple commits without cross-request leakage.
- [ ] Add policies table-by-table with negative cross-school, cross-student and unverified-parent tests.
- [ ] Exercise webhook and reconciliation under the restricted role.
- [ ] Verify role has BYPASSRLS = false, no elevated membership, no schema CREATE, no ownership and no access to unrelated Auth/private objects.
- [ ] Run full API, web and admin CI plus Supabase Security Advisor.
- [ ] Only after all checks pass, prepare a backward-compatible migration and controlled Render connection cutover.

## Release gate

Do not apply this design to production or change Render's database connection until staging passes and the complete migration and rollback plan is reviewed. See DB_LEAST_PRIVILEGE_PLAN.md, DB_ACCESS_MATRIX.md and RELEASE_RUNBOOK.md.


## Fresh live-database and API-source findings (5 November 2026)

### PostgreSQL role boundary

The live role audit confirms:

- Render's current `postgres` role is not a superuser, but has `BYPASSRLS = true`, can create databases/roles, and is a member of several elevated/default roles.
- Supabase's built-in `service_role` also has `BYPASSRLS = true`; it is not a safe replacement for the Render API connection.
- `service_role` is non-login in this project, and `authenticator` is a login role that can assume `anon`, `authenticated`, and `service_role`.
- `anon` and `authenticated` cannot CREATE in `public` or access the `private` schema. They have no public-table DML grants except authenticated SELECT on profiles.
- `postgres` can access the `private` schema. The API runtime must not inherit `postgres`, `service_role`, `supabase_privileged_role`, or any bypass-capable role.

Do not use either built-in privileged role for the new application runtime. A new dedicated login identity must be created with no elevated role memberships, no object ownership, no schema CREATE, and `BYPASSRLS = false`.

### Current API identity bootstrap

The API does not currently set PostgreSQL request claims or tenant context. `get_db()` creates a plain SQLAlchemy Session, and `get_supabase_principal()` verifies the bearer token then calls `resolve_profile()`. That resolver joins `public.profiles` and `public.users`.

A viable staged design is:

1. Verify the Supabase JWT in FastAPI as today.
2. Before the profile lookup, set the verified subject as a transaction-local `request.jwt.claim.sub` value on the same database connection. This allows a carefully scoped own-profile policy using `auth.uid()` to resolve the identity.
3. Give the candidate runtime role an own-profile SELECT policy and a `users` self-row policy that derives the local user ID only through the caller's own profile row.
4. After resolving the trusted profile, set transaction-local school/role context for later table policies. Never derive authorization context from request JSON or user-editable JWT metadata.
5. Reapply verified context whenever SQLAlchemy begins a new transaction after a route commit. The present `get_db()` implementation has no such event hook or context management; this is an implementation prerequisite, not an existing capability.

The custom context values are trusted only because the API sets them after cryptographic JWT verification. A PostgreSQL custom setting is not tamper-proof against arbitrary SQL running as that same application role. This is defense in depth against missing tenant filters and accidental unscoped queries, not a substitute for parameterized SQL or injection prevention.

### Exceptional access paths confirmed in source

- `/auth/bootstrap-admin` uses a static bootstrap header and queries/updates platform-wide user/profile records plus `auth.users`. It is not an ordinary authenticated school request. Keep it disabled until a one-time bootstrap design is reviewed; prefer Supabase Auth Admin API for the Auth identity lookup rather than granting the runtime broad `auth.users` access.
- Student and parent activation verify a Supabase bearer token but query `auth.users` directly for confirmed email, then search activation PIN records before a profile is linked. Prefer the Supabase Auth user endpoint to obtain the verified user's email/confirmation state, and design a dedicated narrow activation access path for contacts, students, profiles, users, guardian links and audit events.
- `/paynow/webhook` has no Supabase principal; it finds an attempt by callback reference/poll URL and performs provider polling and settlement. It needs a separate restricted provider-callback path/identity or a narrowly designed server-only policy. Never let untrusted callback fields select an arbitrary privileged RLS context.
- `/paynow/reconcile` is an authenticated platform-owner operation that scans pending attempts across schools. It requires a dedicated platform/system policy boundary; it must not be implemented as a blanket school bypass.
- The only discovered SECURITY DEFINER function remains `private.handle_new_auth_user()`, owned by `postgres`; preserve its isolation and do not grant the API access to `private`.

### Advisor findings

- Security Advisor: 20 `rls_enabled_no_policy` findings, plus `auth_leaked_password_protection` disabled. The existing profile policy is the only policy.
- Performance Advisor: 26 foreign keys without covering indexes and 18 indexes reported unused. Do not drop unused indexes based on a low-traffic/near-empty database; assess workload and query plans first. Index proposals should be a separate, reviewed performance migration.

References: [Supabase RLS guide](https://supabase.com/docs/guides/database/postgres/row-level-security), [Leaked password protection](https://supabase.com/docs/guides/auth/password-security#password-strength-and-leaked-password-protection).


### Paynow callback policy implications

The current webhook's callback form is not a trusted identity. It is only a signal to poll Paynow. The signed provider poll response, verified against the school's integration key and bound to the stored merchant reference, is authoritative. RLS design must not permit a callback-supplied reference/status to select a privileged tenant or write a payment directly. Reconciliation is a separate owner-authorized cross-school process and must receive only the minimum access needed to poll and settle pending attempts.



### New attendance, timetable and class assignment tables — 5 November 2026

Proposed tables `attendance_sessions`, `attendance_records`, `timetable_entries` and `class_teacher_assignments` are being developed outside the applied migration path. Their proposed migrations enable RLS but deliberately add no browser-facing policies; browser roles therefore remain denied by default. The API currently uses the Render `postgres` role with `BYPASSRLS=true`, so the application-level school and class checks remain the effective boundary until a dedicated least-privilege runtime role and RLS context lifecycle are implemented.

Composite foreign keys are proposed to bind attendance records to their session and student in the same school, bind attendance actors to the school, bind timetable entries to school-owned terms/subjects/teachers/creators, and bind class assignments to school-owned teachers/assigning actors. The supporting composite unique constraints on users, students, terms and subjects are also proposed only.

Teacher authorization is now class-assignment-aware in the API: a teacher sees only assigned-class learners and attendance registers, can enter marks only for assigned classes, and sees timetable periods for assigned classes or periods assigned directly to them. These checks are defense in depth and do not replace the future database policy layer. Staging must test both API tenant context and direct browser-role denial before release.


## Live staging readiness snapshot — 6 December 2026

This is a read-only update to the staging proposal; it does not authorize or apply database changes.

- **Staging project:** `ysshhqbemywakuahhazb`, PostgreSQL 17.12, status `ACTIVE_HEALTHY`.
- **Staging migration ledger:** five recorded migrations, latest `20261118061827`. No proposed financial or tenant-context migration is recorded as applied.
- **Staging advisor:** security check completed with 19 informational `rls_enabled_no_policy` findings. The current advisor result contains no warning-level security findings. The 19 tables remain deny-by-default for roles without table privileges; this finding is not evidence of direct browser access.
- **Performance advisor:** 33 unindexed foreign-key findings and five unused-index candidates were returned. Treat these as review items, not permission to add/drop indexes without query-plan and workload evidence.
- **Production project:** `xivzduvqpuqbecskxaoj` is `INACTIVE`. Production migration state and recovery readiness cannot be verified while it is paused.
- **Render:** service `srv-dbifhi49v7es739svs7g` is configured for automatic deploys from `main`; the latest live deployment remains commit `18ee44a066d2f49371d5a16f6b9e75e6c4a0db02` (5 November 2026). The service's database identity and live health endpoint still require a separately verified runtime check.
- **Vercel:** the latest feature-branch preview for tenant-context commit `d3298ff8d4213976d8a8a6d0136491c61132e58d` is `READY`. The latest recorded production-target deployment remains on `main` commit `084601ad69edd1d262f39ad2fa0a589a886fb455`. A ready preview is not a production release.

### Updated release gates

- [ ] Reconcile the 19 no-policy findings against direct grants for `anon`, `authenticated`, and any future runtime role; preserve deny-by-default behavior.
- [ ] Verify the complete staging schema and migration ledger before rehearsing the proposed financial migration against a representative populated clone.
- [ ] Verify the candidate API role has `BYPASSRLS = false`, no elevated memberships, no schema ownership/CREATE, and only the reviewed grants.
- [ ] Execute positive and negative tenant tests under that restricted role, including cross-school reads/writes and connection-pool reuse.
- [ ] Re-run Supabase security/performance checks after any approved staging DDL and review all findings.
- [ ] Verify Render's live health endpoint, deployed SHA, database identity, and rollback configuration.
- [ ] Recover/verify production Supabase before considering a coordinated production release.

**Decision:** Production remains on HOLD. No hosted migration, role/grant change, production data change, Render deployment, or Vercel production deployment was performed as part of this audit.
