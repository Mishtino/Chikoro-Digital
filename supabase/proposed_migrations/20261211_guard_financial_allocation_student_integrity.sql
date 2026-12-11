-- PROPOSED FOR ISOLATED POSTGRESQL REHEARSAL ONLY.
-- This closes a gap in the existing uniqueness proposal: composite school FKs
-- prevent cross-school allocations, but do not prevent allocating a payment
-- from one learner to another learner in the same school.
--
-- Apply only after the base financial uniqueness proposal has been rehearsed.
-- Do not add this file to the automatic hosted migration chain yet.

BEGIN;

CREATE OR REPLACE FUNCTION public.chikoro_assert_allocation_student_match()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    payment_school_id integer;
    payment_student_id integer;
    invoice_school_id integer;
    invoice_student_id integer;
BEGIN
    SELECT school_id, student_id
      INTO payment_school_id, payment_student_id
      FROM public.payments
     WHERE id = NEW.payment_id
     FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Payment % does not exist', NEW.payment_id;
    END IF;

    SELECT school_id, student_id
      INTO invoice_school_id, invoice_student_id
      FROM public.invoices
     WHERE id = NEW.invoice_id
     FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Invoice % does not exist', NEW.invoice_id;
    END IF;

    IF NEW.school_id IS DISTINCT FROM payment_school_id
       OR NEW.school_id IS DISTINCT FROM invoice_school_id
       OR payment_student_id IS DISTINCT FROM invoice_student_id THEN
        RAISE EXCEPTION
            'Payment allocation must reference the same school and learner for payment % and invoice %',
            NEW.payment_id, NEW.invoice_id
            USING ERRCODE = '23514';
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_payment_allocation_student_match
    ON public.payment_allocations;
CREATE TRIGGER trg_payment_allocation_student_match
BEFORE INSERT OR UPDATE OF school_id, payment_id, invoice_id
ON public.payment_allocations
FOR EACH ROW
EXECUTE FUNCTION public.chikoro_assert_allocation_student_match();

CREATE OR REPLACE FUNCTION public.chikoro_reject_parent_learner_reassignment()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_TABLE_NAME = 'payments' THEN
        IF EXISTS (
            SELECT 1
              FROM public.payment_allocations pa
              JOIN public.invoices i ON i.id = pa.invoice_id
             WHERE pa.payment_id = OLD.id
               AND (
                   pa.school_id IS DISTINCT FROM NEW.school_id
                   OR i.school_id IS DISTINCT FROM NEW.school_id
                   OR i.student_id IS DISTINCT FROM NEW.student_id
               )
        ) THEN
            RAISE EXCEPTION
                'Payment % cannot be reassigned while allocations would cross school or learner boundaries',
                OLD.id USING ERRCODE = '23514';
        END IF;
    ELSIF TG_TABLE_NAME = 'invoices' THEN
        IF EXISTS (
            SELECT 1
              FROM public.payment_allocations pa
              JOIN public.payments p ON p.id = pa.payment_id
             WHERE pa.invoice_id = OLD.id
               AND (
                   pa.school_id IS DISTINCT FROM NEW.school_id
                   OR p.school_id IS DISTINCT FROM NEW.school_id
                   OR p.student_id IS DISTINCT FROM NEW.student_id
               )
        ) THEN
            RAISE EXCEPTION
                'Invoice % cannot be reassigned while allocations would cross school or learner boundaries',
                OLD.id USING ERRCODE = '23514';
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_payment_learner_reassignment_guard
    ON public.payments;
CREATE TRIGGER trg_payment_learner_reassignment_guard
BEFORE UPDATE OF school_id, student_id ON public.payments
FOR EACH ROW
WHEN (OLD.school_id IS DISTINCT FROM NEW.school_id
   OR OLD.student_id IS DISTINCT FROM NEW.student_id)
EXECUTE FUNCTION public.chikoro_reject_parent_learner_reassignment();

DROP TRIGGER IF EXISTS trg_invoice_learner_reassignment_guard
    ON public.invoices;
CREATE TRIGGER trg_invoice_learner_reassignment_guard
BEFORE UPDATE OF school_id, student_id ON public.invoices
FOR EACH ROW
WHEN (OLD.school_id IS DISTINCT FROM NEW.school_id
   OR OLD.student_id IS DISTINCT FROM NEW.student_id)
EXECUTE FUNCTION public.chikoro_reject_parent_learner_reassignment();

COMMIT;
