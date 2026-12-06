-- READ-ONLY diagnostic for the proposed financial uniqueness migration.
-- Run against the Chikoro STAGING database only, before any migration approval.
-- This file contains SELECT statements only. It does not apply DDL or change data.
--
-- Review all returned metrics. A zero duplicate count is necessary but not
-- sufficient for migration approval; inspect the current migration ledger,
-- backups, locks, and complete release checklist separately.
-- populated_financial_tables must equal 3 before treating the audit as a
-- populated-data rehearsal. A zero means the audit ran against empty data.

WITH metrics AS (
    SELECT 'financial_table_presence'::text AS metric,
           count(*)::bigint AS value,
           string_agg(table_name, ', ' ORDER BY table_name) AS detail
    FROM information_schema.tables
    WHERE table_schema = 'public'
      AND table_name IN ('invoices', 'payments', 'payment_allocations')
      AND table_type = 'BASE TABLE'

    UNION ALL
    SELECT 'invoice_rows', count(*)::bigint, NULL::text FROM public.invoices

    UNION ALL
    SELECT 'payment_rows', count(*)::bigint, NULL::text FROM public.payments

    UNION ALL
    SELECT 'payment_allocation_rows', count(*)::bigint, NULL::text
    FROM public.payment_allocations

    UNION ALL
    SELECT 'populated_financial_tables',
           count(*) FILTER (WHERE row_count > 0)::bigint,
           string_agg(table_name || '=' || row_count::text, ', ' ORDER BY table_name)
    FROM (
        SELECT 'invoices'::text AS table_name, count(*)::bigint AS row_count
        FROM public.invoices
        UNION ALL
        SELECT 'payments', count(*)::bigint FROM public.payments
        UNION ALL
        SELECT 'payment_allocations', count(*)::bigint
        FROM public.payment_allocations
    ) table_counts

    UNION ALL
    SELECT 'duplicate_invoice_school_student_term_groups',
           count(*)::bigint, NULL::text
    FROM (
        SELECT school_id, student_id, term_id
        FROM public.invoices
        WHERE term_id IS NOT NULL
        GROUP BY school_id, student_id, term_id
        HAVING count(*) > 1
    ) duplicates

    UNION ALL
    SELECT 'duplicate_payment_school_reference_groups',
           count(*)::bigint, NULL::text
    FROM (
        SELECT school_id, reference
        FROM public.payments
        WHERE reference IS NOT NULL
        GROUP BY school_id, reference
        HAVING count(*) > 1
    ) duplicates

    UNION ALL
    SELECT 'duplicate_payment_invoice_allocation_groups',
           count(*)::bigint, NULL::text
    FROM (
        SELECT payment_id, invoice_id
        FROM public.payment_allocations
        GROUP BY payment_id, invoice_id
        HAVING count(*) > 1
    ) duplicates

    UNION ALL
    SELECT 'cross_school_or_student_allocation_rows',
           count(*)::bigint, NULL::text
    FROM public.payment_allocations pa
    JOIN public.payments p ON p.id = pa.payment_id
    JOIN public.invoices i ON i.id = pa.invoice_id
    WHERE pa.school_id IS DISTINCT FROM p.school_id
       OR pa.school_id IS DISTINCT FROM i.school_id
       OR p.student_id IS DISTINCT FROM i.student_id

    UNION ALL
    SELECT 'proposed_constraint_name_collisions',
           count(*)::bigint,
           string_agg(conname, ', ' ORDER BY conname)
    FROM pg_constraint
    WHERE conname IN (
        'uq_invoice_student_term_per_school',
        'uq_payment_reference_per_school',
        'uq_payment_allocation_per_invoice',
        'uq_invoice_school_id_id',
        'uq_payment_school_id_id',
        'fk_payment_allocation_payment_school',
        'fk_payment_allocation_invoice_school'
    )
)
SELECT metric, value, detail
FROM metrics
ORDER BY metric;
