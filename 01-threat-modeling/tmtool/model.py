"""Loading the YAML model files into one dictionary, plus risk scoring helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from tmtool import MODEL_DIR

MODEL_FILES = ("system.yaml", "assets.yaml", "threats.yaml", "controls.yaml", "requirements.yaml")
STRIDE = (
    "Spoofing",
    "Tampering",
    "Repudiation",
    "Information Disclosure",
    "Denial of Service",
    "Elevation of Privilege",
)


def load_model(model_dir: Path = MODEL_DIR) -> dict[str, Any]:
    """Merge all model files. Duplicate top-level keys across files are an error."""
    merged: dict[str, Any] = {}
    for name in MODEL_FILES:
        with open(model_dir / name, encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
        for key, value in data.items():
            if key in merged:
                raise ValueError(f"top-level key {key!r} defined twice (second time in {name})")
            merged[key] = value
    return merged


def score(likelihood: int, impact: int) -> int:
    return likelihood * impact


def rating(value: int) -> str:
    """5x5 matrix bands. Documented in docs/risk-assessments/methodology.md."""
    if value >= 20:
        return "Critical"
    if value >= 10:
        return "High"
    if value >= 5:
        return "Medium"
    return "Low"


def index(items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {item["id"]: item for item in items}
