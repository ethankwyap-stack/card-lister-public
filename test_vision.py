"""Optional credentials come from environment variables, never private files."""
import vision


def test_optional_key(monkeypatch):
    monkeypatch.delenv("GEMINI_KEY", raising=False)
    assert vision.key() is None
    monkeypatch.setenv("GEMINI_KEY", "example-test-value")
    assert vision.key() == "example-test-value"
