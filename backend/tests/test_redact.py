from ingestion.redact import redact


def test_masks_github_token():
    text, count = redact("GITHUB_TOKEN=ghp_abcdefghijklmnopqrstuvwxyz0123456789")
    assert "ghp_" not in text
    assert count >= 1


def test_masks_password_in_url():
    text, count = redact("DATABASE_URL=postgresql://user:pass123@host.example.com/db")
    assert "pass123" not in text
    assert "user:[REDACTED]@host.example.com" in text
    assert count >= 1


def test_masks_secret_assignments():
    text, _ = redact("API_KEY=abcdef123456 and password: hunter2hunter2")
    assert "abcdef123456" not in text
    assert "hunter2hunter2" not in text


def test_masks_email_and_jwt():
    jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abcdefghijk123456"
    text, _ = redact(f"user dev@example.com sent {jwt}")
    assert "dev@example.com" not in text
    assert "eyJhbGci" not in text


def test_normal_failure_lines_are_unchanged():
    line = "E   ModuleNotFoundError: No module named 'tests.common'"
    assert redact(line) == (line, 0)
    java = "java.lang.NullPointerException: Cannot invoke method getEmail() on null object"
    assert redact(java) == (java, 0)