"""Guard for the Docker build context: keys and local data never reach an image."""

from pathlib import Path

DOCKERIGNORE = Path(__file__).resolve().parents[1] / ".dockerignore"


def test_dockerignore_keeps_secrets_and_data_out_of_the_image() -> None:
    patterns = {
        line.strip()
        for line in DOCKERIGNORE.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    }

    assert {".env", ".env.*", "data/"} <= patterns
    assert not any(pattern.startswith("!") for pattern in patterns), "no exceptions allowed"
