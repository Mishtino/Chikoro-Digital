from pathlib import Path


def test_release_runbook_keeps_supabase_environments_distinct():
    runbook = Path(__file__).resolve().parents[2] / "docs" / "RELEASE_RUNBOOK.md"
    text = runbook.read_text(encoding="utf-8")

    production_id = "xivzduvqpuqbecskxaoj"
    staging_id = "ysshhqbemywakuahhazb"

    assert "Supabase live production-readiness audit" in text
    assert "Supabase live staging-readiness audit" in text
    production_section = text.split("## Supabase live production-readiness audit", 1)[1].split("## ", 1)[0]
    staging_section = text.split("## Supabase live staging-readiness audit", 1)[1]
    assert production_id in production_section
    assert staging_id not in production_section
    assert staging_id in staging_section
    assert "20261118061807" in staging_section
    assert "20261104074727" in production_section
