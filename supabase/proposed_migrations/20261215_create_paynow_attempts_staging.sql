-- Proposed additive staging migration only.
-- Reconciles the absent hosted-staging table with a tenant-bound Paynow contract.
-- Refuses an existing table so partial/drifted objects are inspected, never overwritten.
-- Do not apply to production as part of this proposal.

BEGIN;

DO $paynow_preflight$
BEGIN
  IF to_regclass('public.schools') IS NULL
     OR to_regclass('public.students') IS NULL
     OR to_regclass('public.invoices') IS NULL THEN
    RAISE EXCEPTION
      'Paynow staging migration prerequisites missing: schools, students and invoices must exist';
  END IF;

  IF to_regclass('public.paynow_attempts') IS NOT NULL THEN
    RAISE EXCEPTION
      'public.paynow_attempts already exists; inspect its columns, constraints and indexes before applying';
  END IF;

  -- Never let CREATE INDEX silently collide with a pre-existing object name.
  -- The operator must inspect any same-named index before reconciliation.
  IF to_regclass('public.uq_students_school_id_id') IS NOT NULL THEN
    RAISE EXCEPTION
      'public.uq_students_school_id_id already exists; inspect its definition before applying';
  END IF;

  IF to_regclass('public.uq_invoices_school_id_id') IS NOT NULL THEN
    RAISE EXCEPTION
      'public.uq_invoices_school_id_id already exists; inspect its definition before applying';
  END IF;
END;
$paynow_preflight$;

-- Composite unique indexes make (school_id, id) a valid FK target.
-- Since id is already globally unique, these indexes do not reject valid rows.
CREATE UNIQUE INDEX uq_students_school_id_id ON public.students(school_id, id);
CREATE UNIQUE INDEX uq_invoices_school_id_id ON public.invoices(school_id, id);

CREATE TABLE public.paynow_attempts (
  id SERIAL PRIMARY KEY,
  school_id INTEGER NOT NULL REFERENCES public.schools(id),
  student_id INTEGER,
  invoice_id INTEGER,
  reference VARCHAR(120),
  amount NUMERIC(12,2) NOT NULL,
  currency VARCHAR(3) NOT NULL DEFAULT 'USD',
  status VARCHAR(20) NOT NULL DEFAULT 'created',
  poll_url TEXT,
  paynow_reference VARCHAR(120),
  browser_url TEXT,
  hash_verified BOOLEAN NOT NULL DEFAULT FALSE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT fk_paynow_attempts_student_school
    FOREIGN KEY (school_id, student_id)
    REFERENCES public.students(school_id, id),
  CONSTRAINT fk_paynow_attempts_invoice_school
    FOREIGN KEY (school_id, invoice_id)
    REFERENCES public.invoices(school_id, id)
);

CREATE INDEX ix_paynow_attempts_school_id ON public.paynow_attempts(school_id);
CREATE INDEX ix_paynow_attempts_student_id ON public.paynow_attempts(student_id);
CREATE INDEX ix_paynow_attempts_invoice_id ON public.paynow_attempts(invoice_id);
CREATE INDEX ix_paynow_attempts_reference ON public.paynow_attempts(reference);

-- No browser-facing policies or grants are introduced. With RLS enabled and
-- no policies, anon/authenticated access remains default-deny.
ALTER TABLE public.paynow_attempts ENABLE ROW LEVEL SECURITY;

COMMIT;
