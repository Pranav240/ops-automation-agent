from agent.config import db_url

PARTS = {
    "POSTGRES_USER": "ops",
    "POSTGRES_PASSWORD": "pw",
    "POSTGRES_DB": "ops",
    "POSTGRES_HOST": "localhost",
    "POSTGRES_PORT": "5433",
}


def set_parts(monkeypatch):
    for name, value in PARTS.items():
        monkeypatch.setenv(name, value)


def test_db_url_from_parts(monkeypatch):
    set_parts(monkeypatch)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert db_url() == "postgresql://ops:pw@localhost:5433/ops"


def test_database_url_wins_over_parts(monkeypatch):
    set_parts(monkeypatch)
    hosted = "postgresql://owner:secret@ep-x.ap-southeast-1.aws.neon.tech/neondb?sslmode=require"
    monkeypatch.setenv("DATABASE_URL", f"  {hosted}\n")
    assert db_url() == hosted


def test_empty_database_url_falls_back_to_parts(monkeypatch):
    set_parts(monkeypatch)
    monkeypatch.setenv("DATABASE_URL", "")
    assert db_url() == "postgresql://ops:pw@localhost:5433/ops"
