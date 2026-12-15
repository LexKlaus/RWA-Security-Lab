"""tmtool - load, validate and render the RWA Security Lab threat model (Module 01)."""

from pathlib import Path

MODULE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = MODULE_DIR.parent
MODEL_DIR = MODULE_DIR / "model"
SCHEMA_PATH = MODULE_DIR / "schema" / "threat-model.schema.json"
