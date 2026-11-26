"""Deterministic analytics for validated Meteora DLMM bin snapshots.

All token quantities are normalized with Decimal. Token X and Token Y
quantities remain separate; value_y_equivalent is a local-price estimate,
not USD valuation or executable value.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, localcontext
from enum import Enum
import math

from app.dex.dlmm_data import DLMMBin, DLMMBinsSnapshot


class BinLiquidityType(str, Enum):
    X_ONLY = "x_only"
    Y_ONLY = "y_only"
    MIXED = "mixed"
    EMPTY = "empty"


@dataclass(frozen=True)
class DLMMBinAnalysis:
    """Normalized liquidity metrics for one bin."""

    bin_id: int
    price_y_per_x: float
    liquidity_type: BinLiquidityType
    amount_x: Decimal
    amount_y: Decimal
    value_y_equivalent: Decimal
    is_active: bool


@dataclass(frozen=True)
class DLMMAnalysis:
    """Aggregated analysis of a DLMM snapshot."""

    pool_id: str
    active_bin_id: int
    active_bin: DLMMBinAnalysis
    valuation_price_y_per_x: float
    bins: tuple[DLMMBinAnalysis, ...]

    total_x: Decimal
    total_y: Decimal
    total_value_y_equivalent: Decimal

    x_only_bin_count: int
    y_only_bin_count: int
    mixed_bin_count: int
    empty_bin_count: int

    non_empty_bin_count: int
    max_bin_value_share: float
    value_concentration_hhi: float
    effective_liquidity_bin_count: float


@dataclass(frozen=True)
class DLMMPriceRangeAnalysis:
    """Liquidity metrics for bins whose prices fall in an inclusive range."""

    pool_id: str
    valuation_price_y_per_x: float
    lower_price: float
    upper_price: float
    bins: tuple[DLMMBinAnalysis, ...]

    total_x: Decimal
    total_y: Decimal
    total_value_y_equivalent: Decimal
    bin_count: int
    non_empty_bin_count: int
    share_of_snapshot_value: float


@dataclass(frozen=True)
class DLMMDepthBucket:
    """Liquidity inventory aggregated for a group of bins."""

    bins: tuple[DLMMBinAnalysis, ...]
    total_x: Decimal
    total_y: Decimal
    total_value_y_equivalent: Decimal
    bin_count: int
    non_empty_bin_count: int


@dataclass(frozen=True)
class DLMMPriceDepthAnalysis:
    """Exclusive and cumulative liquidity around a reference price."""

    pool_id: str
    reference_price: float
    valuation_price_y_per_x: float
    below: DLMMDepthBucket
    at: DLMMDepthBucket
    above: DLMMDepthBucket
    at_or_below: DLMMDepthBucket
    at_or_above: DLMMDepthBucket


def _normalized_amount(raw: str, decimals: int) -> Decimal:
    """Convert a raw integer token amount without rounding its digits."""
    with localcontext() as context:
        context.prec = max(80, len(raw) + 8)
        return Decimal(raw).scaleb(-decimals)


def _sum_exact(values) -> Decimal:
    """Sum Decimal values using precision sufficient for the full sum."""
    values = tuple(values)
    if not values:
        return Decimal("0")

    precision = (
        max(len(value.as_tuple().digits) for value in values)
        + len(str(len(values)))
        + 16
    )

    with localcontext() as context:
        context.prec = max(80, precision)
        return sum(values, Decimal("0"))


def _analyze_bin(
    item: DLMMBin,
    snapshot: DLMMBinsSnapshot,
    valuation_price: Decimal,
) -> DLMMBinAnalysis:
    amount_x = _normalized_amount(
        item.amount_x_raw,
        snapshot.token_x_decimals,
    )
    amount_y = _normalized_amount(
        item.amount_y_raw,
        snapshot.token_y_decimals,
    )

    has_x = amount_x > 0
    has_y = amount_y > 0

    if has_x and has_y:
        liquidity_type = BinLiquidityType.MIXED
    elif has_x:
        liquidity_type = BinLiquidityType.X_ONLY
    elif has_y:
        liquidity_type = BinLiquidityType.Y_ONLY
    else:
        liquidity_type = BinLiquidityType.EMPTY

    with localcontext() as context:
        context.prec = max(
            80,
            len(item.amount_x_raw) + len(item.amount_y_raw) + 40,
        )
        value_y_equivalent = amount_x * valuation_price + amount_y

    return DLMMBinAnalysis(
        bin_id=item.bin_id,
        price_y_per_x=item.price_y_per_x,
        liquidity_type=liquidity_type,
        amount_x=amount_x,
        amount_y=amount_y,
        value_y_equivalent=value_y_equivalent,
        is_active=item.bin_id == snapshot.active_bin_id,
    )


def _share(numerator: Decimal, denominator: Decimal) -> float:
    if denominator <= 0:
        return 0.0
    with localcontext() as context:
        context.prec = 80
        return float(numerator / denominator)


def analyze_dlmm_snapshot(
    snapshot: DLMMBinsSnapshot,
) -> DLMMAnalysis:
    """Analyze normalized token balances, bin types, and value concentration."""
    if not isinstance(snapshot, DLMMBinsSnapshot):
        raise TypeError("snapshot must be a DLMMBinsSnapshot")

    active_item = next(
        item for item in snapshot.bins
        if item.bin_id == snapshot.active_bin_id
    )
    valuation_price = Decimal(str(active_item.price_y_per_x))

    bins = tuple(
        _analyze_bin(item, snapshot, valuation_price)
        for item in snapshot.bins
    )

    total_x = _sum_exact(item.amount_x for item in bins)
    total_y = _sum_exact(item.amount_y for item in bins)
    total_value = _sum_exact(
        item.value_y_equivalent for item in bins
    )

    non_empty = tuple(
        item for item in bins
        if item.liquidity_type is not BinLiquidityType.EMPTY
    )

    shares = tuple(
        _share(item.value_y_equivalent, total_value)
        for item in non_empty
    )

    max_share = max(shares, default=0.0)
    hhi = sum(share * share for share in shares)
    effective_bins = 1.0 / hhi if hhi > 0 else 0.0

    active_bin = next(
        item for item in bins
        if item.bin_id == snapshot.active_bin_id
    )

    return DLMMAnalysis(
        pool_id=snapshot.pool_id,
        active_bin_id=snapshot.active_bin_id,
        active_bin=active_bin,
        valuation_price_y_per_x=float(valuation_price),
        bins=bins,
        total_x=total_x,
        total_y=total_y,
        total_value_y_equivalent=total_value,
        x_only_bin_count=sum(
            item.liquidity_type is BinLiquidityType.X_ONLY
            for item in bins
        ),
        y_only_bin_count=sum(
            item.liquidity_type is BinLiquidityType.Y_ONLY
            for item in bins
        ),
        mixed_bin_count=sum(
            item.liquidity_type is BinLiquidityType.MIXED
            for item in bins
        ),
        empty_bin_count=sum(
            item.liquidity_type is BinLiquidityType.EMPTY
            for item in bins
        ),
        non_empty_bin_count=len(non_empty),
        max_bin_value_share=max_share,
        value_concentration_hhi=hhi,
        effective_liquidity_bin_count=effective_bins,
    )


def analyze_dlmm_price_range(
    snapshot: DLMMBinsSnapshot,
    lower_price: float,
    upper_price: float,
) -> DLMMPriceRangeAnalysis:
    """Analyze bins with prices inside [lower_price, upper_price], inclusive."""
    if not isinstance(snapshot, DLMMBinsSnapshot):
        raise TypeError("snapshot must be a DLMMBinsSnapshot")

    validated_prices = []
    for name, value in (
        ("lower_price", lower_price),
        ("upper_price", upper_price),
    ):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{name} must be positive and finite")
        try:
            numeric_value = float(value)
        except (OverflowError, ValueError):
            raise ValueError(f"{name} must be positive and finite") from None
        if not math.isfinite(numeric_value) or numeric_value <= 0:
            raise ValueError(f"{name} must be positive and finite")
        validated_prices.append(numeric_value)

    lower_price, upper_price = validated_prices

    if lower_price > upper_price:
        raise ValueError("lower_price must be <= upper_price")

    active_item = next(
        item for item in snapshot.bins
        if item.bin_id == snapshot.active_bin_id
    )
    valuation_price = Decimal(str(active_item.price_y_per_x))

    all_bins = tuple(
        _analyze_bin(item, snapshot, valuation_price)
        for item in snapshot.bins
    )

    selected = tuple(
        item for item in all_bins
        if lower_price <= item.price_y_per_x <= upper_price
    )

    total_x = _sum_exact(item.amount_x for item in selected)
    total_y = _sum_exact(item.amount_y for item in selected)
    total_value = _sum_exact(
        item.value_y_equivalent for item in selected
    )

    snapshot_value = _sum_exact(
        item.value_y_equivalent for item in all_bins
    )

    non_empty_count = sum(
        item.liquidity_type is not BinLiquidityType.EMPTY
        for item in selected
    )

    return DLMMPriceRangeAnalysis(
        pool_id=snapshot.pool_id,
        valuation_price_y_per_x=float(valuation_price),
        lower_price=lower_price,
        upper_price=float(upper_price),
        bins=selected,
        total_x=total_x,
        total_y=total_y,
        total_value_y_equivalent=total_value,
        bin_count=len(selected),
        non_empty_bin_count=non_empty_count,
        share_of_snapshot_value=_share(total_value, snapshot_value),
    )


def analyze_dlmm_price_depth(
    snapshot: DLMMBinsSnapshot,
    reference_price: float,
) -> DLMMPriceDepthAnalysis:
    """Group snapshot inventory around a reference price.

    The below, at, and above buckets are mutually exclusive.
    The cumulative buckets include bins at the reference price.

    Values use the active bin's price as a common valuation reference.
    This is an inventory estimate, not executable swap depth.
    """
    if not isinstance(snapshot, DLMMBinsSnapshot):
        raise TypeError("snapshot must be a DLMMBinsSnapshot")

    if isinstance(reference_price, bool) or not isinstance(
        reference_price, (int, float)
    ):
        raise ValueError("reference_price must be positive and finite")

    try:
        numeric_reference = float(reference_price)
    except (OverflowError, ValueError):
        raise ValueError(
            "reference_price must be positive and finite"
        ) from None

    if not math.isfinite(numeric_reference) or numeric_reference <= 0:
        raise ValueError("reference_price must be positive and finite")

    active_item = next(
        item for item in snapshot.bins
        if item.bin_id == snapshot.active_bin_id
    )
    valuation_price = Decimal(str(active_item.price_y_per_x))

    analyzed_bins = tuple(
        _analyze_bin(item, snapshot, valuation_price)
        for item in snapshot.bins
    )

    below_bins = tuple(
        item for item in analyzed_bins
        if item.price_y_per_x < numeric_reference
    )
    at_bins = tuple(
        item for item in analyzed_bins
        if item.price_y_per_x == numeric_reference
    )
    above_bins = tuple(
        item for item in analyzed_bins
        if item.price_y_per_x > numeric_reference
    )

    def make_bucket(items: tuple[DLMMBinAnalysis, ...]) -> DLMMDepthBucket:
        return DLMMDepthBucket(
            bins=items,
            total_x=_sum_exact(item.amount_x for item in items),
            total_y=_sum_exact(item.amount_y for item in items),
            total_value_y_equivalent=_sum_exact(
                item.value_y_equivalent for item in items
            ),
            bin_count=len(items),
            non_empty_bin_count=sum(
                item.liquidity_type is not BinLiquidityType.EMPTY
                for item in items
            ),
        )

    return DLMMPriceDepthAnalysis(
        pool_id=snapshot.pool_id,
        reference_price=numeric_reference,
        valuation_price_y_per_x=float(valuation_price),
        below=make_bucket(below_bins),
        at=make_bucket(at_bins),
        above=make_bucket(above_bins),
        at_or_below=make_bucket(below_bins + at_bins),
        at_or_above=make_bucket(at_bins + above_bins),
    )
