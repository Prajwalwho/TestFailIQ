import pytest

import security


@pytest.fixture(autouse=True)
def isolate_environment(monkeypatch):
    """No real database, no leftover rate-limit state, no admin token unless a test sets one."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("ADMIN_TOKEN", raising=False)
    security.reset_limits()