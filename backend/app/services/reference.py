"""Fictional reference data for Modules 02 and 03 (asset register, custody book, investors).

The JSON files in ``app/data`` are the single source: the database seed, the demo and the tests all load
them from here. Every value is fictional.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cache
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
BPS = 10_000


def parse_ts(value: str) -> int:
    """ISO-8601 UTC timestamp (``...Z``) to Unix seconds. Naive timestamps are refused."""
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError(f"timestamp without timezone: {value!r}")
    return int(dt.astimezone(UTC).timestamp())


def format_ts(ts: int) -> str:
    return datetime.fromtimestamp(ts, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass(frozen=True)
class AssetRef:
    code: str
    name: str
    issuer_name: str
    maturity: int
    coupon_bps: int
    eligible: bool
    haircut_bps: int
    reference_price_pct_e4: int

    def is_eligible_at(self, ts: int) -> bool:
        """Same rule as ``AssetRegistry.isEligible``: switched on and not yet matured."""
        return self.eligible and ts < self.maturity

    def eligible_value(self, market_value: int, ts: int) -> int:
        """Same integer arithmetic as ``AssetRegistry.eligibleValue`` (floor per position)."""
        if not self.is_eligible_at(ts):
            return 0
        return market_value * (BPS - self.haircut_bps) // BPS

    def reference_value(self, quantity: int) -> int:
        """Independent valuation in token base units: quantity (face units) x price (% of face, 4 dp)."""
        return quantity * self.reference_price_pct_e4


@dataclass(frozen=True)
class BookPosition:
    position_code: str
    asset_code: str
    account_code: str
    quantity: int


@cache
def _load(name: str) -> dict:
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


def bonds_data() -> dict:
    return _load("fictional_bonds.json")


def investors_data() -> dict:
    return _load("fictional_investors.json")


def platform_data() -> dict:
    return _load("fictional_platform.json")


def assets() -> dict[str, AssetRef]:
    out = {}
    for a in bonds_data()["assets"]:
        out[a["code"]] = AssetRef(
            code=a["code"],
            name=a["name"],
            issuer_name=a["issuer_name"],
            maturity=parse_ts(a["maturity"]),
            coupon_bps=a["coupon_bps"],
            eligible=a["eligible"],
            haircut_bps=a["haircut_bps"],
            reference_price_pct_e4=a["reference_price_pct_e4"],
        )
    return out


def custody_book() -> list[BookPosition]:
    return [BookPosition(**p) for p in bonds_data()["custody_book"]]


def custodian_code() -> str:
    return bonds_data()["custodian"]["code"]
