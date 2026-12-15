-- Proposed additive staging migration only.
-- Reconciles the absent hosted-staging table to the reviewed canonical model.
-- Deliberately refuses an existing table so partial/drifted objects are inspected,
-- never silently overwritten. Do not apply to production as part of this proposal.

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
END;
$paynow_preflight$;

-- Composite unique keys let the new table prove tenant and learner ownership
-- in the database, rather than trusting independently valid integer IDs.
CREATE UNIQUE INDEX ux_students_school_id_id
  ON public.students (school_id, id);
CREATE UNIQUE INDEX ux_invoices_school_student_id
  ON public.invoices (school_id, student_id, id);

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
  CONSTRAINT ck_paynow_invoice_requires_student
    CHECK (invoice_id IS NULL OR student_id IS NOT NULL),
  CONSTRAINT fk_paynow_student_school
    FOREIGN KEY (school_id, student_id)
    REFERENCES public.students (school_id, id),
  CONSTRAINT fk_paynow_invoice_school_student
    FOREIGN KEY (school_id, student_id, invoice_id)
    REFERENCES public.invoices (school_id, student_id, id)
);

CREATE INDEX ix_paynow_attempts_school_id
  ON public.paynow_attempts(school_id);
CREATE INDEX ix_paynow_attempts_student_id
  ON public.paynow_attempts(student_id);
CREATE INDEX ix_paynow_attempts_invoice_id
  ON public.paynow_attempts(invoice_id);
CREATE INDEX ix_paynow_attempts_reference
  ON public.paynow_attempts(reference);

-- Payment attempts contain school and learner identifiers. Keep browser roles
-- denied until reviewed tenant-scoped policies are introduced separately.
ALTER TABLE public.paynow_attempts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.paynow_attempts FORCE ROW LEVEL SECURITY;

COMMIT;
