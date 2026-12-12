import pytest


@pytest.fixture(autouse=True)
def isolated_founders_dir(tmp_path, monkeypatch):
    """Never read or write the owner's real shared ACAS Founders pass in tests."""
    shared = tmp_path / "shared-founders"
    monkeypatch.setenv("ACAS_FOUNDERS_DIR", str(shared))
    return shared
