# Tenant-isolation staging acceptance matrix

Status: release-gate specification; no database changes are authorized by this document.

## Observed staging baseline

Read-only catalog inspection of the Chikoro Digital staging project on 15 December 2026 found 20 public tables. Row-level security is enabled on all 20, but only `profiles` has a policy. No table has FORCE ROW LEVEL SECURITY enabled.

| Table | RLS | Policy count |
|---|---:|---:|
| assessments | enabled | 0 |
| audit_logs | enabled | 0 |
| contacts | enabled | 0 |
| fee_items | enabled | 0 |
| fee_structure_items | enabled | 0 |
| fee_structures | enabled | 0 |
| guardian_links | enabled | 0 |
| invoice_lines | enabled | 0 |
| invoices | enabled | 0 |
| marks | enabled | 0 |
| notifications | enabled | 0 |
| payment_allocations | enabled | 0 |
| payments | enabled | 0 |
| profiles | enabled | 1 |
| receipts | enabled | 0 |
| schools | enabled | 0 |
| students | enabled | 0 |
| subjects | enabled | 0 |
| terms | enabled | 0 |
| users | enabled | 0 |

RLS enabled without a matching policy normally denies access to browser roles; it is not evidence that intended school workflows are correctly authorized. The absence of FORCE RLS also means table owners and roles with BYPASSRLS require separate scrutiny.

## Required identities and invariants

Test using distinct real JWT identities and database connections, not mocked role strings alone:

- School A owner/headmaster and School B owner/headmaster.
- School A and School B teachers, including an unassigned teacher.
- School A and School B bursars.
- Students linked to one school only.
- Parents with active verified guardian links, plus unverified, inactive and cross-school links.
- Vortex/platform operator and support identities.
- The actual Render runtime database role, captured from the deployed service without exposing credentials.

For every school-owned row, derive tenant scope from the authenticated identity and trusted relationship records. A caller-supplied `school_id` must never override that scope.

## Minimum negative and positive tests

| Data family | Positive case | Required denial |
|---|---|---|
| schools, users, profiles, contacts | authorized school administrator sees permitted school records | another school's records; platform flag must not elevate school role |
| students, guardian_links | student sees self; parent sees active verified linked child | unrelated child, inactive link, unverified link, cross-school link |
| subjects, terms, assessments, marks | owner sees school data; teacher sees assigned classes and permitted own drafts | unassigned class, another school, teacher approval/publication |
| fee structures/items, invoices/lines, payments, allocations, receipts | owner/headmaster/bursar see permitted finance data | teacher/student/parent finance access; another school's invoice/payment |
| attendance and notifications (where present in later migrations) | authorized role sees permitted records | draft leakage, unrelated learner, cross-school access |
| audit_logs | authorized audit reader sees permitted audit scope | mutation or enumeration by ordinary school roles |

For each endpoint and table, test SELECT, INSERT, UPDATE and DELETE independently. Verify that UPDATE cannot move a row to another school, and that foreign-key references cannot combine identifiers from different schools.

## Database-level acceptance

1. Inspect grants to `PUBLIC`, `anon` and `authenticated` for tables, sequences and functions. Revoke unintended browser access explicitly.
2. Exercise direct PostgREST/browser-role requests; API-only tests are insufficient.
3. Verify policy expressions use trusted JWT/profile membership and active school relationships.
4. Verify `FORCE ROW LEVEL SECURITY` where appropriate after checking owner, migration and service-role behavior.
5. Test SECURITY DEFINER functions for fixed search_path, minimal grants and explicit tenant checks.
6. Test connection-pool reuse across two tenant identities to detect leaked session state.
7. Verify the Render runtime role is not a table owner or BYPASSRLS role unless a documented, narrowly scoped server-side design requires it.
8. Confirm service-role credentials never reach browser bundles, logs or API responses.

## Staging rehearsal and release evidence

- Use a disposable/approved staging snapshot and record its migration ledger before changes.
- Apply proposed migrations only after explicit staging approval; capture preflight, migration output and postflight catalogs.
- Preserve and compare financial row counts, totals, payment references and allocations before/after.
- Exercise rollback/recovery on a separate rehearsal copy; do not improvise rollback against production.
- Attach test reports, SQL catalog output, Render role evidence and Vercel preview identifiers to the release review.
- Production remains HOLD until every applicable positive and negative test passes and reviewers approve the complete migration set.

## Current blocker

The staging catalog currently has RLS enabled on all 20 listed tables but policies on only `profiles`. This document specifies the evidence required; it does not claim the missing policies have been implemented or that hosted tenant isolation has passed.
