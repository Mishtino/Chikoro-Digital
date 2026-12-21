-- PROPOSED FOR STAGING ONLY — NOT PART OF THE AUTOMATIC SUPABASE MIGRATION SET.
--
-- Read-only production audit on 2026-11-05 found:
--   * zero duplicate non-NULL payment references
--   * zero duplicate (payment_id, invoice_id) allocation pairs
--   * zero duplicate (school_id, student_id, term_id) invoices
-- This migration adds database uniqueness backstops consistent with the
-- SQLAlchemy models. It does not alter or rewrite financial data.
--
-- Apply only to a staging clone after the original live migration history has
-- been recovered and the resulting constraints have been verified there.
-- ALTER TABLE ... UNIQUE takes locks while PostgreSQL builds its indexes;
-- review table size/traffic and use an approved concurrent-index rollout if
-- the production workload requires avoiding that lock.

BEGIN;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conrelid = 'public.invoices'::regclass
          AND conname = 'uq_invoice_student_term_per_school'
    ) THEN
        RAISE EXCEPTION
            'uq_invoice_student_term_per_school already exists; inspect it before applying this proposal';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conrelid = 'public.payments'::regclass
          AND conname = 'uq_payment_reference_per_school'
    ) THEN
        RAISE EXCEPTION
            'uq_payment_reference_per_school already exists; inspect it before applying this proposal';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conrelid = 'public.payment_allocations'::regclass
          AND conname = 'uq_payment_allocation_per_invoice'
    ) THEN
        RAISE EXCEPTION
            'uq_payment_allocation_per_invoice already exists; inspect it before applying this proposal';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM public.invoices
        WHERE term_id IS NOT NULL
        GROUP BY school_id, student_id, term_id
        HAVING COUNT(*) > 1
    ) THEN
        RAISE EXCEPTION
            'Duplicate learner/term invoices exist within a school; resolve before applying this proposal';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM public.payments
        WHERE reference IS NOT NULL
        GROUP BY school_id, reference
        HAVING COUNT(*) > 1
    ) THEN
        RAISE EXCEPTION
            'Duplicate payment references exist within a school; resolve before applying this proposal';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM public.payment_allocations
        GROUP BY payment_id, invoice_id
        HAVING COUNT(*) > 1
    ) THEN
        RAISE EXCEPTION
            'Duplicate payment/invoice allocation pairs exist; resolve before applying this proposal';
    END IF;
END
$$;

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
END
$$;

-- The canonical schema already created single-column FKs on payment_id
-- and invoice_id. Keep only the stronger tenant-aware composite constraints:
-- otherwise PostgreSQL may report the legacy constraint name first for a
-- missing parent, defeating the named-constraint contract in the rehearsal.
ALTER TABLE public.payment_allocations
    DROP CONSTRAINT IF EXISTS payment_allocations_payment_id_fkey;
ALTER TABLE public.payment_allocations
    DROP CONSTRAINT IF EXISTS payment_allocations_invoice_id_fkey;

ALTER TABLE public.payment_allocations
    ADD CONSTRAINT fk_payment_allocation_payment_school
    FOREIGN KEY (school_id, payment_id)
    REFERENCES public.payments (school_id, id);

ALTER TABLE public.payment_allocations
    ADD CONSTRAINT fk_payment_allocation_invoice_school
    FOREIGN KEY (school_id, invoice_id)
    REFERENCES public.invoices (school_id, id);


-- Composite school foreign keys prevent cross-school links, but they do not
-- prevent a payment for learner A being allocated to learner B in the same
-- school. Enforce learner equality on allocation writes and prevent later
-- parent-row edits from invalidating an existing allocation.
CREATE FUNCTION public.enforce_payment_allocation_student_match()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public
AS $function$
DECLARE
    payment_student_id integer;
    invoice_student_id integer;
    payment_found boolean;
    invoice_found boolean;
BEGIN
    IF TG_TABLE_NAME = 'payment_allocations' THEN
        SELECT student_id INTO payment_student_id
        FROM public.payments
        WHERE id = NEW.payment_id AND school_id = NEW.school_id
        FOR UPDATE;
        payment_found := FOUND;

        SELECT student_id INTO invoice_student_id
        FROM public.invoices
        WHERE id = NEW.invoice_id AND school_id = NEW.school_id
        FOR UPDATE;
        invoice_found := FOUND;

        -- Let the named composite foreign keys report missing or cross-school parents.
        -- SELECT INTO alone cannot distinguish no row from an existing NULL value.
        IF NOT payment_found OR NOT invoice_found THEN
            RETURN NEW;
        END IF;

        IF payment_student_id IS NULL
           OR invoice_student_id IS NULL
           OR payment_student_id IS DISTINCT FROM invoice_student_id THEN
            RAISE EXCEPTION 'Payment allocation payment and invoice must belong to the same student'
                USING ERRCODE = '23514';
        END IF;
    ELSIF TG_TABLE_NAME = 'payments' THEN
        IF EXISTS (
            SELECT 1
            FROM public.payment_allocations pa
            JOIN public.invoices i ON i.id = pa.invoice_id
            WHERE pa.payment_id = NEW.id
              AND (pa.school_id <> NEW.school_id
                   OR i.school_id <> NEW.school_id
                   OR i.student_id IS DISTINCT FROM NEW.student_id)
        ) THEN
            RAISE EXCEPTION 'Payment update would invalidate an existing learner allocation'
                USING ERRCODE = '23514';
        END IF;
    ELSIF TG_TABLE_NAME = 'invoices' THEN
        IF EXISTS (
            SELECT 1
            FROM public.payment_allocations pa
            JOIN public.payments p ON p.id = pa.payment_id
            WHERE pa.invoice_id = NEW.id
              AND (pa.school_id <> NEW.school_id
                   OR p.school_id <> NEW.school_id
                   OR p.student_id IS DISTINCT FROM NEW.student_id)
        ) THEN
            RAISE EXCEPTION 'Invoice update would invalidate an existing learner allocation'
                USING ERRCODE = '23514';
        END IF;
    END IF;

    RETURN NEW;
END
$function$;

REVOKE ALL ON FUNCTION public.enforce_payment_allocation_student_match() FROM PUBLIC;

CREATE TRIGGER trg_payment_allocation_student_match
BEFORE INSERT OR UPDATE ON public.payment_allocations
FOR EACH ROW EXECUTE FUNCTION public.enforce_payment_allocation_student_match();

CREATE TRIGGER trg_payment_student_match
BEFORE UPDATE OF school_id, student_id ON public.payments
FOR EACH ROW EXECUTE FUNCTION public.enforce_payment_allocation_student_match();

CREATE TRIGGER trg_invoice_student_match
BEFORE UPDATE OF school_id, student_id ON public.invoices
FOR EACH ROW EXECUTE FUNCTION public.enforce_payment_allocation_student_match();

COMMIT;
