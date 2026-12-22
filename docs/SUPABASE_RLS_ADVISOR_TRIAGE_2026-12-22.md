# Supabase RLS advisor triage — 22 December 2026

This note records a live, read-only comparison of the Chikoro staging and production databases. It classifies the Supabase `rls_enabled_no_policy` advisor finding; it does not authorize schema, grant, policy, role, or production changes.

## Verified observations

Both projects were queried directly through the Supabase connection. The catalog query counted policies per public ordinary/partitioned table and returned only tables with RLS enabled and zero policies.

| Environment | PostgreSQL | Public tables with RLS | RLS enabled, zero policies | FORCE RLS |
|---|---:|---:|---:|---:|
| Staging | 17.12 | 20 | 19 | 0 |
| Production | 17.11 | 21 | 20 | 0 |

The 19 zero-policy tables common to both environments are:

- assessments
- audit_logs
- contacts
- fee_items
- fee_structure_items
- fee_structures
- guardian_links
- invoice_lines
- invoices
- marks
- notifications
- payment_allocations
- payments
- receipts
- schools
- students
- subjects
- terms
- users

Production additionally reports `public.paynow_attempts` with RLS enabled and zero policies. The table is absent in staging.

Supabase Security Advisor returned the `rls_enabled_no_policy` finding at INFO level: 19 findings in staging and 20 in production. Production additionally returned `auth_leaked_password_protection` at WARN level. Staging did not return that warning.

## Security interpretation

RLS enabled with no applicable policy is fail-closed for roles subject to RLS: ordinary SELECT/UPDATE/DELETE visibility is denied, and INSERT checks have no permissive policy. This is not proof of a usable tenant-isolation design and is not proof that privileged paths are safe.

Important exceptions and remaining risks:

- Table owners normally bypass RLS unless FORCE ROW LEVEL SECURITY is enabled.
- Roles with BYPASSRLS (including Supabase `service_role`) bypass RLS.
- A table with no policy may be intentionally inaccessible to browser roles, but must be explicitly classified as such.
- A backend using a privileged owner/service identity can defeat the apparent fail-closed posture.
- The lack of policies on core tenant and finance tables means there is no demonstrated school-scoped policy model on those tables yet.

Do not add broad policies merely to silence the advisor. First define each table's intended actor matrix (platform operator, school admin, staff, learner, guardian, backend runtime), then add least-privilege policies and prove cross-school denial using the actual application runtime identity.

## Required release actions

1. Maintain an explicit policy-coverage allowlist for tables intentionally having zero policies.
2. Treat unexpected zero-policy tables as a staging release failure.
3. Design and rehearse a non-owner, non-superuser, NOINHERIT, non-BYPASSRLS backend identity.
4. Verify no direct or transitive SET/INHERIT path to privileged roles.
5. FORCE RLS on runtime-owned tenant tables in the isolated rehearsal, then test school A vs school B read/write/reassignment attempts.
6. Reconcile the production-only Paynow table before any staging financial migration rehearsal is accepted as representative.
7. Enable leaked-password protection in production only through a separately approved configuration change.

## Reproduction

Run `supabase/rehearsal/rls_enabled_no_policy_audit.sql` against each environment. It uses `BEGIN READ ONLY` and `ROLLBACK`; it does not mutate schema or data.

## Safety boundary

This is evidence and release documentation only. No policies, grants, roles, migrations, secrets, production data, or deployments were changed. Production remains on HOLD.
