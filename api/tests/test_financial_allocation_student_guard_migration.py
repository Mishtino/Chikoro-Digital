from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
MIGRATION = ROOT / "supabase" / "proposed_migrations" / "20261211_guard_financial_allocation_student_integrity.sql"


def test_allocation_write_guard_checks_school_and_learner_identity():
    sql = MIGRATION.read_text(encoding="utf-8")

    assert "BEFORE INSERT OR UPDATE OF school_id, payment_id, invoice_id" in sql
    assert "payment_student_id IS DISTINCT FROM invoice_student_id" in sql
    assert "NEW.school_id IS DISTINCT FROM payment_school_id" in sql
    assert "NEW.school_id IS DISTINCT FROM invoice_school_id" in sql
    assert "FOR SHARE" in sql


def test_parent_learner_reassignment_is_rejected_when_allocations_exist():
    sql = MIGRATION.read_text(encoding="utf-8")

    assert "trg_payment_learner_reassignment_guard" in sql
    assert "trg_invoice_learner_reassignment_guard" in sql
    assert "BEFORE UPDATE OF school_id, student_id ON public.payments" in sql
    assert "BEFORE UPDATE OF school_id, student_id ON public.invoices" in sql
    assert "i.student_id IS DISTINCT FROM NEW.student_id" in sql
    assert "p.student_id IS DISTINCT FROM NEW.student_id" in sql


def test_migration_is_transactional_and_does_not_enter_automatic_chain():
    sql = MIGRATION.read_text(encoding="utf-8")

    assert sql.startswith("-- PROPOSED FOR ISOLATED POSTGRESQL REHEARSAL ONLY.")
    assert "BEGIN;" in sql
    assert "COMMIT;" in sql
