-- PROPOSED FOR STAGING ONLY — NOT PART OF THE AUTOMATIC SUPABASE MIGRATION SET.
--
-- Adds school AND learner binding to payment allocations, and school binding
-- to receipts. Existing constraints are accepted only when their definitions
-- exactly match this proposal; same-name/different-definition constraints fail closed.
-- Test on disposable PostgreSQL before hosted staging.
--
-- ALTER TABLE UNIQUE/FK operations take locks; review table size and traffic
-- before any separately approved production rollout.

BEGIN;

-- A fresh disposable schema created from the current SQLAlchemy metadata may
-- already contain these constraints. Reuse only exact definitions; never trust
-- a matching name alone.
CREATE OR REPLACE FUNCTION pg_temp.ensure_finance_constraint(
    p_table regclass,
    p_name text,
    p_expected_definition text,
    p_ddl text
) RETURNS void
LANGUAGE plpgsql
AS $$
DECLARE
    existing_definition text;
BEGIN
    SELECT pg_get_constraintdef(c.oid)
      INTO existing_definition
      FROM pg_constraint c
     WHERE c.conrelid = p_table
       AND c.conname = p_name;

    IF existing_definition IS NOT NULL THEN
        IF regexp_replace(lower(existing_definition), '\s+', ' ', 'g')
           <> regexp_replace(lower(p_expected_definition), '\s+', ' ', 'g') THEN
            RAISE EXCEPTION 'Constraint %.% exists with a different definition: %',
                p_table, p_name, existing_definition;
        END IF;
        RETURN;
    END IF;

    EXECUTE p_ddl;

    SELECT pg_get_constraintdef(c.oid)
      INTO existing_definition
      FROM pg_constraint c
     WHERE c.conrelid = p_table
       AND c.conname = p_name;

    IF existing_definition IS NULL
       OR regexp_replace(lower(existing_definition), '\s+', ' ', 'g')
          <> regexp_replace(lower(p_expected_definition), '\s+', ' ', 'g') THEN
        RAISE EXCEPTION 'Constraint %.% was not created with the expected definition',
            p_table, p_name;
    END IF;
END;
$$;

-- Add the nullable learner key when running against a legacy schema. If the
-- ORM-created rehearsal schema already has it, validate rather than reject it.
ALTER TABLE public.payment_allocations
    ADD COLUMN IF NOT EXISTS student_id integer;

DO $$
DECLARE
    learner_key_type text;
BEGIN
    SELECT data_type INTO learner_key_type
      FROM information_schema.columns
     WHERE table_schema = 'public'
       AND table_name = 'payment_allocations'
       AND column_name = 'student_id';

    IF learner_key_type IS DISTINCT FROM 'integer' THEN
        RAISE EXCEPTION 'payment_allocations.student_id must be integer; found %',
            learner_key_type;
    END IF;

    IF EXISTS (
        SELECT 1 FROM public.invoices
        WHERE term_id IS NOT NULL
        GROUP BY school_id, student_id, term_id HAVING COUNT(*) > 1
    ) THEN
        RAISE EXCEPTION 'Duplicate learner/term invoices exist within a school';
    END IF;

    IF EXISTS (
        SELECT 1 FROM public.payments
        WHERE reference IS NOT NULL
        GROUP BY school_id, reference HAVING COUNT(*) > 1
    ) THEN
        RAISE EXCEPTION 'Duplicate payment references exist within a school';
    END IF;

    IF EXISTS (
        SELECT 1 FROM public.payment_allocations
        GROUP BY payment_id, invoice_id HAVING COUNT(*) > 1
    ) THEN
        RAISE EXCEPTION 'Duplicate payment/invoice allocation pairs exist';
    END IF;

    IF EXISTS (
        SELECT 1
          FROM public.invoices i
          LEFT JOIN public.students s
            ON s.school_id = i.school_id AND s.id = i.student_id
         WHERE s.id IS NULL
    ) THEN
        RAISE EXCEPTION 'Cross-school or orphan invoice learner links exist; resolve before adding tenant foreign keys';
    END IF;

    IF EXISTS (
        SELECT 1
          FROM public.payments p
          LEFT JOIN public.students s
            ON s.school_id = p.school_id AND s.id = p.student_id
         WHERE s.id IS NULL
    ) THEN
        RAISE EXCEPTION 'Cross-school or orphan payment learner links exist; resolve before adding tenant foreign keys';
    END IF;

    IF EXISTS (
        SELECT 1
          FROM public.payment_allocations pa
          JOIN public.payments p ON p.id = pa.payment_id
          JOIN public.invoices i ON i.id = pa.invoice_id
         WHERE pa.school_id <> p.school_id
            OR pa.school_id <> i.school_id
            OR p.student_id <> i.student_id
            OR (pa.student_id IS NOT NULL AND pa.student_id <> p.student_id)
    ) THEN
        RAISE EXCEPTION 'Cross-school or cross-student payment allocations exist; resolve before adding tenant foreign keys';
    END IF;

    IF EXISTS (
        SELECT 1
          FROM public.receipts r
          JOIN public.payments p ON p.id = r.payment_id
         WHERE r.school_id <> p.school_id
    ) THEN
        RAISE EXCEPTION 'Cross-school receipt/payment links exist; resolve before adding tenant foreign keys';
    END IF;
END
$$;

-- Backfill only missing keys. A conflicting pre-existing value was rejected
-- above and is never silently overwritten.
UPDATE public.payment_allocations pa
   SET student_id = p.student_id
  FROM public.payments p
 WHERE p.id = pa.payment_id
   AND p.school_id = pa.school_id
   AND pa.student_id IS NULL;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM public.payment_allocations WHERE student_id IS NULL) THEN
        RAISE EXCEPTION 'Could not derive student_id for every payment allocation';
    END IF;
END
$$;

ALTER TABLE public.payment_allocations
    ALTER COLUMN student_id SET NOT NULL;

CREATE INDEX IF NOT EXISTS ix_payment_allocations_student_id
    ON public.payment_allocations (student_id);

-- Unique keys required as composite-FK targets, plus financial uniqueness.
-- students.id is globally unique, but PostgreSQL still needs the explicit
-- school/id candidate key to support tenant-aware composite references.
SELECT pg_temp.ensure_finance_constraint(
    'public.students', 'uq_students_school_id_id',
    'UNIQUE (school_id, id)',
    'ALTER TABLE public.students ADD CONSTRAINT uq_students_school_id_id UNIQUE (school_id, id)'
);

SELECT pg_temp.ensure_finance_constraint(
    'public.invoices', 'uq_invoice_student_term_per_school',
    'UNIQUE (school_id, student_id, term_id)',
    'ALTER TABLE public.invoices ADD CONSTRAINT uq_invoice_student_term_per_school UNIQUE (school_id, student_id, term_id)'
);
SELECT pg_temp.ensure_finance_constraint(
    'public.payments', 'uq_payment_reference_per_school',
    'UNIQUE (school_id, reference)',
    'ALTER TABLE public.payments ADD CONSTRAINT uq_payment_reference_per_school UNIQUE (school_id, reference)'
);
SELECT pg_temp.ensure_finance_constraint(
    'public.invoices', 'uq_invoice_school_id_id',
    'UNIQUE (school_id, id)',
    'ALTER TABLE public.invoices ADD CONSTRAINT uq_invoice_school_id_id UNIQUE (school_id, id)'
);
SELECT pg_temp.ensure_finance_constraint(
    'public.payments', 'uq_payment_school_id_id',
    'UNIQUE (school_id, id)',
    'ALTER TABLE public.payments ADD CONSTRAINT uq_payment_school_id_id UNIQUE (school_id, id)'
);
SELECT pg_temp.ensure_finance_constraint(
    'public.payment_allocations', 'uq_payment_allocation_per_invoice',
    'UNIQUE (payment_id, invoice_id)',
    'ALTER TABLE public.payment_allocations ADD CONSTRAINT uq_payment_allocation_per_invoice UNIQUE (payment_id, invoice_id)'
);
SELECT pg_temp.ensure_finance_constraint(
    'public.invoices', 'uq_invoice_school_student_id',
    'UNIQUE (school_id, student_id, id)',
    'ALTER TABLE public.invoices ADD CONSTRAINT uq_invoice_school_student_id UNIQUE (school_id, student_id, id)'
);
SELECT pg_temp.ensure_finance_constraint(
    'public.payments', 'uq_payment_school_student_id',
    'UNIQUE (school_id, student_id, id)',
    'ALTER TABLE public.payments ADD CONSTRAINT uq_payment_school_student_id UNIQUE (school_id, student_id, id)'
);

SELECT pg_temp.ensure_finance_constraint(
    'public.payment_allocations', 'fk_payment_allocation_payment_school_student',
    'FOREIGN KEY (school_id, student_id, payment_id) REFERENCES payments(school_id, student_id, id)',
    'ALTER TABLE public.payment_allocations ADD CONSTRAINT fk_payment_allocation_payment_school_student FOREIGN KEY (school_id, student_id, payment_id) REFERENCES public.payments (school_id, student_id, id)'
);
SELECT pg_temp.ensure_finance_constraint(
    'public.payment_allocations', 'fk_payment_allocation_invoice_school_student',
    'FOREIGN KEY (school_id, student_id, invoice_id) REFERENCES invoices(school_id, student_id, id)',
    'ALTER TABLE public.payment_allocations ADD CONSTRAINT fk_payment_allocation_invoice_school_student FOREIGN KEY (school_id, student_id, invoice_id) REFERENCES public.invoices (school_id, student_id, id)'
);
SELECT pg_temp.ensure_finance_constraint(
    'public.invoices', 'fk_invoice_student_school',
    'FOREIGN KEY (school_id, student_id) REFERENCES students(school_id, id)',
    'ALTER TABLE public.invoices ADD CONSTRAINT fk_invoice_student_school FOREIGN KEY (school_id, student_id) REFERENCES public.students (school_id, id)'
);
SELECT pg_temp.ensure_finance_constraint(
    'public.payments', 'fk_payment_student_school',
    'FOREIGN KEY (school_id, student_id) REFERENCES students(school_id, id)',
    'ALTER TABLE public.payments ADD CONSTRAINT fk_payment_student_school FOREIGN KEY (school_id, student_id) REFERENCES public.students (school_id, id)'
);

SELECT pg_temp.ensure_finance_constraint(
    'public.receipts', 'fk_receipt_payment_school',
    'FOREIGN KEY (school_id, payment_id) REFERENCES payments(school_id, id)',
    'ALTER TABLE public.receipts ADD CONSTRAINT fk_receipt_payment_school FOREIGN KEY (school_id, payment_id) REFERENCES public.payments (school_id, id)'
);

COMMIT;
