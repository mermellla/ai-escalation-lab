"""Vercel Services entrypoint for the read-only FastAPI demo."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend" / "src"))

from escalation_lab.api import app  # noqa: E402

__all__ = ["app"]
