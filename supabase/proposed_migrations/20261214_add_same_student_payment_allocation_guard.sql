-- PROPOSED FOR STAGING ONLY — apply only after
-- 20261105_add_financial_uniqueness_backstops.sql has been reviewed and
-- rehearsed successfully. This migration adds a database-enforced invariant:
-- an allocation's payment and invoice must belong to the same school AND
-- the same student. It does not change payment amounts or allocation values.
--
-- The preflight aborts before any DML when existing rows disagree. The
-- backfill copies the payment's student_id only after the preflight proves
-- that the linked invoice belongs to that same student and school.

BEGIN;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'payment_allocations'
          AND column_name = 'student_id'
    ) THEN
        RAISE EXCEPTION
            'payment_allocations.student_id already exists; inspect schema before applying proposal';
    END IF;

    IF EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname IN (
            'uq_payment_school_student_id', 'uq_invoice_school_student_id',
            'fk_payment_allocation_payment_school_student',
            'fk_payment_allocation_invoice_school_student'
        )
    ) THEN
        RAISE EXCEPTION
            'same-student financial constraints already exist; inspect schema before applying proposal';
    END IF;

    -- LEFT JOIN is essential: an orphaned payment/invoice must fail closed.
    -- INNER JOIN silently drops those allocation rows from the preflight.
    IF EXISTS (
        SELECT 1
        FROM public.payment_allocations pa
        LEFT JOIN public.payments p ON p.id = pa.payment_id
        LEFT JOIN public.invoices i ON i.id = pa.invoice_id
        WHERE p.id IS NULL
           OR i.id IS NULL
           OR pa.school_id IS DISTINCT FROM p.school_id
           OR pa.school_id IS DISTINCT FROM i.school_id
           OR p.student_id IS DISTINCT FROM i.student_id
    ) THEN
        RAISE EXCEPTION
            'Cross-school, cross-student, or orphaned payment allocations exist; resolve before applying proposal';
    END IF;
END
$$;

ALTER TABLE public.payment_allocations
    ADD COLUMN student_id INTEGER;

UPDATE public.payment_allocations pa
SET student_id = p.student_id
FROM public.payments p
WHERE p.id = pa.payment_id
  AND pa.school_id = p.school_id;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM public.payment_allocations pa
        LEFT JOIN public.payments p
          ON p.id = pa.payment_id
         AND p.school_id = pa.school_id
         AND p.student_id = pa.student_id
        LEFT JOIN public.invoices i
          ON i.id = pa.invoice_id
         AND i.school_id = pa.school_id
         AND i.student_id = pa.student_id
        WHERE p.id IS NULL OR i.id IS NULL
    ) THEN
        RAISE EXCEPTION
            'Allocation backfill did not establish matching school and student ownership';
    END IF;
END
$$;

ALTER TABLE public.payment_allocations
    ALTER COLUMN student_id SET NOT NULL;

ALTER TABLE public.payments
    ADD CONSTRAINT uq_payment_school_student_id
    UNIQUE (school_id, student_id, id);

ALTER TABLE public.invoices
    ADD CONSTRAINT uq_invoice_school_student_id
    UNIQUE (school_id, student_id, id);

ALTER TABLE public.payment_allocations
    ADD CONSTRAINT fk_payment_allocation_payment_school_student
    FOREIGN KEY (school_id, student_id, payment_id)
    REFERENCES public.payments (school_id, student_id, id);

ALTER TABLE public.payment_allocations
    ADD CONSTRAINT fk_payment_allocation_invoice_school_student
    FOREIGN KEY (school_id, student_id, invoice_id)
    REFERENCES public.invoices (school_id, student_id, id);

COMMIT;
