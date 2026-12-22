-- PROPOSED FOR STAGING ONLY — NOT PART OF THE AUTOMATIC SUPABASE MIGRATION SET.
--
-- Adds school AND learner binding to payment allocations, and school binding
-- to receipts. Static preflight refuses existing duplicates, orphaned or
-- mismatched relationships. Test on disposable PostgreSQL before hosted staging.
--
-- ALTER TABLE UNIQUE/FK operations take locks; review table size and traffic
-- before any separately approved production rollout.

BEGIN;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid='public.invoices'::regclass AND conname='uq_invoice_student_term_per_school')
       OR EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid='public.payments'::regclass AND conname='uq_payment_reference_per_school')
       OR EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid='public.payment_allocations'::regclass AND conname='uq_payment_allocation_per_invoice')
       OR EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid='public.invoices'::regclass AND conname='uq_invoice_school_student_id')
       OR EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid='public.payments'::regclass AND conname='uq_payment_school_student_id')
       OR EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid='public.payment_allocations'::regclass AND conname IN ('fk_payment_allocation_payment_school_student','fk_payment_allocation_invoice_school_student'))
       OR EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid='public.receipts'::regclass AND conname='fk_receipt_payment_school')
    THEN
        RAISE EXCEPTION 'One or more proposed financial constraints already exist; inspect definitions before retrying';
    END IF;

    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema='public' AND table_name='payment_allocations' AND column_name='student_id'
    ) THEN
        RAISE EXCEPTION 'payment_allocations.student_id already exists; inspect and reconcile it before applying this proposal';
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
END
$$;

-- Preserve the existing uniqueness backstops.
ALTER TABLE public.invoices
    ADD CONSTRAINT uq_invoice_student_term_per_school
    UNIQUE (school_id, student_id, term_id);

ALTER TABLE public.payments
    ADD CONSTRAINT uq_payment_reference_per_school
    UNIQUE (school_id, reference);

ALTER TABLE public.invoices
    ADD CONSTRAINT uq_invoice_school_id_id UNIQUE (school_id, id);

ALTER TABLE public.payments
    ADD CONSTRAINT uq_payment_school_id_id UNIQUE (school_id, id);

ALTER TABLE public.payment_allocations
    ADD CONSTRAINT uq_payment_allocation_per_invoice
    UNIQUE (payment_id, invoice_id);

-- Reject invalid legacy links before deriving the allocation's learner key.
DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM public.payment_allocations pa
        JOIN public.payments p ON p.id = pa.payment_id
        JOIN public.invoices i ON i.id = pa.invoice_id
        WHERE pa.school_id <> p.school_id
           OR pa.school_id <> i.school_id
           OR p.student_id <> i.student_id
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

-- Store the learner key on each allocation so PostgreSQL can enforce that
-- payment and invoice belong to the same school AND the same learner.
ALTER TABLE public.payment_allocations
    ADD COLUMN student_id integer;

UPDATE public.payment_allocations pa
SET student_id = p.student_id
FROM public.payments p
WHERE p.id = pa.payment_id
  AND p.school_id = pa.school_id;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM public.payment_allocations WHERE student_id IS NULL) THEN
        RAISE EXCEPTION 'Could not derive student_id for every payment allocation';
    END IF;
END
$$;

ALTER TABLE public.payment_allocations
    ALTER COLUMN student_id SET NOT NULL;

CREATE INDEX ix_payment_allocations_student_id
    ON public.payment_allocations (student_id);

ALTER TABLE public.invoices
    ADD CONSTRAINT uq_invoice_school_student_id
    UNIQUE (school_id, student_id, id);

ALTER TABLE public.payments
    ADD CONSTRAINT uq_payment_school_student_id
    UNIQUE (school_id, student_id, id);

ALTER TABLE public.payment_allocations
    ADD CONSTRAINT fk_payment_allocation_payment_school_student
    FOREIGN KEY (school_id, student_id, payment_id)
    REFERENCES public.payments (school_id, student_id, id);

ALTER TABLE public.payment_allocations
    ADD CONSTRAINT fk_payment_allocation_invoice_school_student
    FOREIGN KEY (school_id, student_id, invoice_id)
    REFERENCES public.invoices (school_id, student_id, id);

-- Receipts must belong to the same school as their referenced payment.
ALTER TABLE public.receipts
    ADD CONSTRAINT fk_receipt_payment_school
    FOREIGN KEY (school_id, payment_id)
    REFERENCES public.payments (school_id, id);

COMMIT;
