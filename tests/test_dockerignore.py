"""Guards for the ignore files: keys and local data never reach git or a Docker image."""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DOCKERIGNORE = REPO_ROOT / ".dockerignore"
GITIGNORE = REPO_ROOT / ".gitignore"
STREAMLIT_SECRETS = ".streamlit/secrets.toml"


def read_patterns(path: Path) -> set[str]:
    return {
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    }


def test_dockerignore_keeps_secrets_and_data_out_of_the_image() -> None:
    patterns = read_patterns(DOCKERIGNORE)

    # The Dockerfile copies .streamlit/, so a local secrets file would enter the image.
    assert {".env", ".env.*", STREAMLIT_SECRETS, "data/"} <= patterns
    assert not any(pattern.startswith("!") for pattern in patterns), "no exceptions allowed"


def test_gitignore_keeps_the_streamlit_secrets_file_out_of_git() -> None:
    patterns = read_patterns(GITIGNORE)

    assert {".env", STREAMLIT_SECRETS} <= patterns
    assert f"!{STREAMLIT_SECRETS}" not in patterns
