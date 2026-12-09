"""requirements.txt (Docker) and pyproject.toml (Vercel) must list the same runtime deps."""

import tomllib
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent


def test_dependency_lists_match():
    pyproject = tomllib.loads((BACKEND / "pyproject.toml").read_text())["project"]["dependencies"]
    lines = (BACKEND / "requirements.txt").read_text().splitlines()
    requirements = [line.strip() for line in lines if line.strip() and not line.startswith("#")]
    assert sorted(pyproject) == sorted(requirements)
