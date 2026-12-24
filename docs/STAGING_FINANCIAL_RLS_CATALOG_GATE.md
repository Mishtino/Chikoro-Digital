# Staging financial RLS catalog gate

This command is a **read-only structural and effective-privilege check** against
the Chikoro Digital Supabase staging project. It does not apply migrations,
create roles, add policies, grant privileges, or modify data.

## Run

From the repository root, with the API dependencies installed:

```sh
CHIKORO_STAGING_PROJECT_REF=ysshhqbemywakuahhazb \
CHIKORO_STAGING_DATABASE_URL='postgresql://…@db.ysshhqbemywakuahhazb.supabase.co:5432/postgres' \
python scripts/check_staging_financial_rls_catalog.py
```

The script refuses to connect unless both the explicit project reference and
database hostname match the approved staging project. Each connection is
started with PostgreSQL `default_transaction_read_only=on`. Do not substitute
the production project reference or production connection string.

## What it checks

- The five core financial tables exist: students, invoices, payments,
  payment_allocations and receipts.
- Row-level security and FORCE ROW LEVEL SECURITY are enabled on each table.
- At least one policy is present on each table.
- The `chikoro_runtime` role exists and is neither SUPERUSER nor BYPASSRLS.
- Effective SELECT, INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES and TRIGGER
  privileges are absent for browser roles `anon` and `authenticated`.
  PostgreSQL's `has_table_privilege` includes inherited and PUBLIC grants.
- Permissive policies do not contain unconditional `USING (true)` or
  `WITH CHECK (true)` predicates for the commands to which those predicates apply.
  Restrictive policies are not flagged by this unconditional-permissive check.

Exit status is 0 only when these structural and browser-privilege checks pass,
1 when catalog blockers are found, and 2 when configuration or connection
preconditions fail.

## Important limitation

Rejecting unconditional permissive predicates is only a guard against obvious
open policies. A scoped-looking predicate can still be semantically wrong,
and a policy count is not proof of tenant isolation. This gate does not verify
school ownership, elevated role membership, ownership/bypass behavior,
transaction-local tenant context, or cross-school read/write denial. Those
must continue to be tested by isolated PostgreSQL finance API/RLS and
tenant-context rehearsals. A structural pass must never be used alone as
release approval.
