"""Validated, immutable data models for Meteora DLMM bin snapshots."""

from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass
from typing import Any


_MAX_SAFE_INTEGER = 2**53 - 1


def _finite(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _raw_amount(value: Any, field: str) -> None:
    if not isinstance(value, str) or not re.fullmatch(r"\d+", value):
        raise ValueError(f"{field} must be an unsigned integer string")


@dataclass(frozen=True)
class DLMMBin:
    """One DLMM bin, retaining token amounts in their raw integer units."""

    bin_id: int
    price_y_per_x: float
    amount_x_raw: str
    amount_y_raw: str
    liquidity_supply_raw: str | None = None

    def __post_init__(self) -> None:
        if (
            isinstance(self.bin_id, bool)
            or not isinstance(self.bin_id, int)
            or abs(self.bin_id) > _MAX_SAFE_INTEGER
        ):
            raise ValueError("bin_id must be a safe integer")

        if not _finite(self.price_y_per_x) or self.price_y_per_x <= 0:
            raise ValueError("price_y_per_x must be positive and finite")

        _raw_amount(self.amount_x_raw, "amount_x_raw")
        _raw_amount(self.amount_y_raw, "amount_y_raw")

        if self.liquidity_supply_raw is not None:
            _raw_amount(self.liquidity_supply_raw, "liquidity_supply_raw")


@dataclass(frozen=True)
class DLMMBinsSnapshot:
    """One point-in-time view of a Meteora DLMM pool's bin window."""

    pool_id: str
    token_x_address: str
    token_y_address: str
    token_x_decimals: int
    token_y_decimals: int
    active_bin_id: int
    bin_step_bps: int
    bins: tuple[DLMMBin, ...]
    observed_at: float
    source: str = "meteora-sdk-solana-rpc"

    def __post_init__(self) -> None:
        for field in (
            "pool_id",
            "token_x_address",
            "token_y_address",
            "source",
        ):
            value = getattr(self, field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field} must be a non-empty string")

        for field in ("token_x_decimals", "token_y_decimals"):
            value = getattr(self, field)
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not 0 <= value <= 255
            ):
                raise ValueError(f"{field} must be an integer between 0 and 255")

        if (
            isinstance(self.active_bin_id, bool)
            or not isinstance(self.active_bin_id, int)
            or abs(self.active_bin_id) > _MAX_SAFE_INTEGER
        ):
            raise ValueError("active_bin_id must be a safe integer")

        if (
            isinstance(self.bin_step_bps, bool)
            or not isinstance(self.bin_step_bps, int)
            or not 1 <= self.bin_step_bps <= 10_000
        ):
            raise ValueError("bin_step_bps must be between 1 and 10000")

        if not _finite(self.observed_at) or self.observed_at < 0:
            raise ValueError("observed_at must be a non-negative finite timestamp")

        bins = tuple(self.bins)
        object.__setattr__(self, "bins", bins)

        if not bins:
            raise ValueError("bins must not be empty")

        if not all(isinstance(item, DLMMBin) for item in bins):
            raise ValueError("every bins entry must be a DLMMBin")

        ids = [item.bin_id for item in bins]

        if ids != sorted(ids):
            raise ValueError("bins must be sorted by bin_id")

        if len(ids) != len(set(ids)):
            raise ValueError("bins must not contain duplicate IDs")

        if any(right != left + 1 for left, right in zip(ids, ids[1:])):
            raise ValueError("bin IDs must be contiguous")

        if self.active_bin_id not in ids:
            raise ValueError("active_bin_id must exist in bins")

        expected_ratio = 1 + self.bin_step_bps / 10_000

        for left, right in zip(bins, bins[1:]):
            actual_ratio = right.price_y_per_x / left.price_y_per_x
            if not math.isclose(
                actual_ratio,
                expected_ratio,
                rel_tol=1e-9,
                abs_tol=1e-12,
            ):
                raise ValueError("bin prices do not match bin_step_bps")

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable representation."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DLMMBinsSnapshot:
        """Build a validated snapshot from the reader's JSON object."""
        if not isinstance(data, dict):
            raise ValueError("snapshot must be an object")

        allowed = {
            "pool_id",
            "token_x_address",
            "token_y_address",
            "token_x_decimals",
            "token_y_decimals",
            "active_bin_id",
            "bin_step_bps",
            "bins",
            "observed_at",
            "source",
        }

        unknown = set(data) - allowed
        if unknown:
            raise ValueError(f"unknown snapshot fields: {sorted(unknown)}")

        raw_bins = data.get("bins")
        if not isinstance(raw_bins, (list, tuple)):
            raise ValueError("bins must be a list")

        bins = []
        for index, item in enumerate(raw_bins):
            if not isinstance(item, dict):
                raise ValueError(f"bin #{index} must be an object")

            try:
                bins.append(DLMMBin(**item))
            except TypeError as exc:
                raise ValueError(f"invalid fields in bin #{index}: {exc}") from exc

        values = {key: value for key, value in data.items() if key != "bins"}
        return cls(bins=tuple(bins), **values)
