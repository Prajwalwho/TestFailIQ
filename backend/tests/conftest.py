import pytest


@pytest.fixture(autouse=True)
def no_database(monkeypatch):
    """Tests must never touch a real database, even if DATABASE_URL is set in the shell."""
    monkeypatch.delenv("DATABASE_URL", raising=False)