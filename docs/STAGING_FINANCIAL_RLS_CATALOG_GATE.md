# Staging financial RLS catalog gate

This command is a **read-only structural check** against the Chikoro Digital
Supabase staging project. It does not apply migrations, create roles, add
policies, grant privileges, or modify data.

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
- Row-level security is enabled and FORCE ROW LEVEL SECURITY is enabled on
  each table.
- At least one policy is present on each table.
- The `chikoro_runtime` role exists and is neither SUPERUSER nor BYPASSRLS.
- The validated invoice-to-student and payment-to-student foreign keys use
  both `school_id` and `student_id`, referencing `students(school_id, id)`.
- Each named composite foreign key is attached to its exact expected owning
  table (`public.invoices` or `public.payments`) and references
  `public.students`. Constraint names and definitions alone are insufficient.

Exit status is 0 only when all structural checks pass, 1 when catalog blockers
are found, and 2 when configuration or connection preconditions fail.

## Important limitation

A policy count is not proof that a policy is correctly scoped. This gate does
not verify policy expressions, effective grants, ownership/bypass behavior,
transaction-local tenant context, or cross-school read/write denial. Those
must continue to be tested by the PostgreSQL finance API/RLS and tenant-context
rehearsals. A structural pass must never be used alone as release approval.
