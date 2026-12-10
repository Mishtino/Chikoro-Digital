-- PROPOSED FOR STAGING ONLY — NOT PART OF THE AUTOMATIC SUPABASE MIGRATION SET.
--
-- Adds database-enforced school AND student ownership to payment allocations.
-- Apply only to a disposable staging clone after recovering migration history.
-- This migration does not authorize production DDL.

BEGIN;

DO $$
DECLARE
    existing_definition text;
BEGIN
    -- Accept pre-existing constraints only when their full definitions match.
    -- A same-name constraint with different columns must stop the rehearsal.
    SELECT pg_get_constraintdef(oid) INTO existing_definition FROM pg_constraint
    WHERE conrelid = 'public.invoices'::regclass AND conname = 'uq_invoice_student_term_per_school';
    IF existing_definition IS NOT NULL AND existing_definition <> 'UNIQUE (school_id, student_id, term_id)' THEN
        RAISE EXCEPTION 'uq_invoice_student_term_per_school has unexpected definition: %', existing_definition;
    END IF;

    SELECT pg_get_constraintdef(oid) INTO existing_definition FROM pg_constraint
    WHERE conrelid = 'public.payments'::regclass AND conname = 'uq_payment_reference_per_school';
    IF existing_definition IS NOT NULL AND existing_definition <> 'UNIQUE (school_id, reference)' THEN
        RAISE EXCEPTION 'uq_payment_reference_per_school has unexpected definition: %', existing_definition;
    END IF;

    SELECT pg_get_constraintdef(oid) INTO existing_definition FROM pg_constraint
    WHERE conrelid = 'public.payment_allocations'::regclass AND conname = 'uq_payment_allocation_per_invoice';
    IF existing_definition IS NOT NULL AND existing_definition <> 'UNIQUE (payment_id, invoice_id)' THEN
        RAISE EXCEPTION 'uq_payment_allocation_per_invoice has unexpected definition: %', existing_definition;
    END IF;

    SELECT pg_get_constraintdef(oid) INTO existing_definition FROM pg_constraint
    WHERE conrelid = 'public.invoices'::regclass AND conname = 'uq_invoice_school_id_id';
    IF existing_definition IS NOT NULL AND existing_definition <> 'UNIQUE (school_id, id)' THEN
        RAISE EXCEPTION 'uq_invoice_school_id_id has unexpected definition: %', existing_definition;
    END IF;

    SELECT pg_get_constraintdef(oid) INTO existing_definition FROM pg_constraint
    WHERE conrelid = 'public.payments'::regclass AND conname = 'uq_payment_school_id_id';
    IF existing_definition IS NOT NULL AND existing_definition <> 'UNIQUE (school_id, id)' THEN
        RAISE EXCEPTION 'uq_payment_school_id_id has unexpected definition: %', existing_definition;
    END IF;

    SELECT pg_get_constraintdef(oid) INTO existing_definition FROM pg_constraint
    WHERE conrelid = 'public.invoices'::regclass AND conname = 'uq_invoice_school_student_id';
    IF existing_definition IS NOT NULL AND existing_definition <> 'UNIQUE (school_id, student_id, id)' THEN
        RAISE EXCEPTION 'uq_invoice_school_student_id has unexpected definition: %', existing_definition;
    END IF;

    SELECT pg_get_constraintdef(oid) INTO existing_definition FROM pg_constraint
    WHERE conrelid = 'public.payments'::regclass AND conname = 'uq_payment_school_student_id';
    IF existing_definition IS NOT NULL AND existing_definition <> 'UNIQUE (school_id, student_id, id)' THEN
        RAISE EXCEPTION 'uq_payment_school_student_id has unexpected definition: %', existing_definition;
    END IF;
END
$$;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM public.invoices
        WHERE term_id IS NOT NULL
        GROUP BY school_id, student_id, term_id HAVING COUNT(*) > 1
    ) THEN
        RAISE EXCEPTION 'Duplicate learner/term invoices exist';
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
        FROM public.payment_allocations pa
        JOIN public.payments p ON p.id = pa.payment_id
        JOIN public.invoices i ON i.id = pa.invoice_id
        -- IS DISTINCT FROM is required here: ordinary <> comparisons return UNKNOWN for NULLs.
        -- Treat a missing tenant/student identity as a mismatch and abort before adding constraints.
        WHERE pa.school_id IS DISTINCT FROM p.school_id
           OR pa.school_id IS DISTINCT FROM i.school_id
           OR p.school_id IS DISTINCT FROM i.school_id
           OR p.student_id IS DISTINCT FROM i.student_id
    ) THEN
        RAISE EXCEPTION 'Cross-school or cross-student allocations exist';
    END IF;
END
$$;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid = 'public.invoices'::regclass AND conname = 'uq_invoice_student_term_per_school') THEN
        ALTER TABLE public.invoices ADD CONSTRAINT uq_invoice_student_term_per_school UNIQUE (school_id, student_id, term_id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid = 'public.payments'::regclass AND conname = 'uq_payment_reference_per_school') THEN
        ALTER TABLE public.payments ADD CONSTRAINT uq_payment_reference_per_school UNIQUE (school_id, reference);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid = 'public.invoices'::regclass AND conname = 'uq_invoice_school_id_id') THEN
        ALTER TABLE public.invoices ADD CONSTRAINT uq_invoice_school_id_id UNIQUE (school_id, id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid = 'public.payments'::regclass AND conname = 'uq_payment_school_id_id') THEN
        ALTER TABLE public.payments ADD CONSTRAINT uq_payment_school_id_id UNIQUE (school_id, id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid = 'public.invoices'::regclass AND conname = 'uq_invoice_school_student_id') THEN
        ALTER TABLE public.invoices ADD CONSTRAINT uq_invoice_school_student_id UNIQUE (school_id, student_id, id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid = 'public.payments'::regclass AND conname = 'uq_payment_school_student_id') THEN
        ALTER TABLE public.payments ADD CONSTRAINT uq_payment_school_student_id UNIQUE (school_id, student_id, id);
    END IF;
END
$$;

ALTER TABLE public.payment_allocations ADD COLUMN IF NOT EXISTS student_id integer;

UPDATE public.payment_allocations pa
SET student_id = p.student_id
FROM public.payments p
WHERE p.id = pa.payment_id
  AND p.school_id = pa.school_id;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM public.payment_allocations WHERE student_id IS NULL) THEN
        RAISE EXCEPTION 'Could not safely backfill allocation student identity';
    END IF;
END
$$;

ALTER TABLE public.payment_allocations
    ALTER COLUMN student_id SET NOT NULL;

DO $finance$
DECLARE
    existing_definition text;
BEGIN
    SELECT pg_get_constraintdef(oid) INTO existing_definition
    FROM pg_constraint
    WHERE conrelid = 'public.payment_allocations'::regclass
      AND conname = 'uq_payment_allocation_per_invoice';
    IF existing_definition IS NOT NULL
       AND existing_definition <> 'UNIQUE (payment_id, invoice_id)' THEN
        RAISE EXCEPTION 'uq_payment_allocation_per_invoice has unexpected definition: %', existing_definition;
    END IF;

    SELECT pg_get_constraintdef(oid) INTO existing_definition
    FROM pg_constraint
    WHERE conrelid = 'public.payment_allocations'::regclass
      AND conname = 'fk_payment_allocation_payment_school_student';
    IF existing_definition IS NOT NULL
       AND existing_definition <> 'FOREIGN KEY (school_id, student_id, payment_id) REFERENCES payments(school_id, student_id, id)' THEN
        RAISE EXCEPTION 'fk_payment_allocation_payment_school_student has unexpected definition: %', existing_definition;
    END IF;

    SELECT pg_get_constraintdef(oid) INTO existing_definition
    FROM pg_constraint
    WHERE conrelid = 'public.payment_allocations'::regclass
      AND conname = 'fk_payment_allocation_invoice_school_student';
    IF existing_definition IS NOT NULL
       AND existing_definition <> 'FOREIGN KEY (school_id, student_id, invoice_id) REFERENCES invoices(school_id, student_id, id)' THEN
        RAISE EXCEPTION 'fk_payment_allocation_invoice_school_student has unexpected definition: %', existing_definition;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.payment_allocations'::regclass
          AND conname = 'uq_payment_allocation_per_invoice'
    ) THEN
        ALTER TABLE public.payment_allocations
            ADD CONSTRAINT uq_payment_allocation_per_invoice
            UNIQUE (payment_id, invoice_id);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.payment_allocations'::regclass
          AND conname = 'fk_payment_allocation_payment_school_student'
    ) THEN
        ALTER TABLE public.payment_allocations
            ADD CONSTRAINT fk_payment_allocation_payment_school_student
            FOREIGN KEY (school_id, student_id, payment_id)
            REFERENCES public.payments (school_id, student_id, id);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.payment_allocations'::regclass
          AND conname = 'fk_payment_allocation_invoice_school_student'
    ) THEN
        ALTER TABLE public.payment_allocations
            ADD CONSTRAINT fk_payment_allocation_invoice_school_student
            FOREIGN KEY (school_id, student_id, invoice_id)
            REFERENCES public.invoices (school_id, student_id, id);
    END IF;
END
$finance$;

COMMIT;
