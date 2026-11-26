from decimal import Decimal
import unittest

from app.dex.dlmm_data import DLMMBin, DLMMBinsSnapshot
from app.dex.dlmm_analysis import (
    BinLiquidityType,
    analyze_dlmm_snapshot,
    analyze_dlmm_price_range,
    analyze_dlmm_price_depth,
)


def make_snapshot():
    step = 1 + 4 / 10_000
    base_price = 70.0

    bins = (
        DLMMBin(
            bin_id=-2,
            price_y_per_x=base_price,
            amount_x_raw="1000000000",
            amount_y_raw="0",
        ),
        DLMMBin(
            bin_id=-1,
            price_y_per_x=base_price * step,
            amount_x_raw="0",
            amount_y_raw="2000000",
        ),
        DLMMBin(
            bin_id=0,
            price_y_per_x=base_price * step**2,
            amount_x_raw="2000000000",
            amount_y_raw="1000000",
        ),
        DLMMBin(
            bin_id=1,
            price_y_per_x=base_price * step**3,
            amount_x_raw="0",
            amount_y_raw="0",
        ),
        DLMMBin(
            bin_id=2,
            price_y_per_x=base_price * step**4,
            amount_x_raw="0",
            amount_y_raw="0",
        ),
    )

    return DLMMBinsSnapshot(
        pool_id="TestPool",
        token_x_address="TokenX",
        token_y_address="TokenY",
        token_x_decimals=9,
        token_y_decimals=6,
        active_bin_id=0,
        bin_step_bps=4,
        bins=bins,
        observed_at=1_800_000_000.0,
    )


def decimal_from_raw(raw, decimals):
    """Build an exact Decimal string without context-dependent rounding."""
    if decimals == 0:
        return Decimal(raw)

    raw = raw.zfill(decimals + 1)
    return Decimal(f"{raw[:-decimals]}.{raw[-decimals:]}")


class TestDLMMBinAnalysis(unittest.TestCase):

    def test_classifies_all_bin_types(self):
        result = analyze_dlmm_snapshot(make_snapshot())

        self.assertEqual(result.x_only_bin_count, 1)
        self.assertEqual(result.y_only_bin_count, 1)
        self.assertEqual(result.mixed_bin_count, 1)
        self.assertEqual(result.empty_bin_count, 2)

    def test_bin_classification(self):
        result = analyze_dlmm_snapshot(make_snapshot())

        classifications = {
            item.bin_id: item.liquidity_type
            for item in result.bins
        }

        self.assertEqual(
            classifications[-2],
            BinLiquidityType.X_ONLY,
        )
        self.assertEqual(
            classifications[-1],
            BinLiquidityType.Y_ONLY,
        )
        self.assertEqual(
            classifications[0],
            BinLiquidityType.MIXED,
        )
        self.assertEqual(
            classifications[1],
            BinLiquidityType.EMPTY,
        )

    def test_normalizes_token_amounts(self):
        result = analyze_dlmm_snapshot(make_snapshot())

        self.assertEqual(result.total_x, Decimal("3"))
        self.assertEqual(result.total_y, Decimal("3"))

    def test_identifies_active_bin(self):
        result = analyze_dlmm_snapshot(make_snapshot())

        self.assertEqual(result.active_bin_id, 0)
        self.assertEqual(result.active_bin.bin_id, 0)
        self.assertTrue(result.active_bin.is_active)
        self.assertEqual(result.active_bin.amount_x, Decimal("2"))
        self.assertEqual(result.active_bin.amount_y, Decimal("1"))

    def test_only_active_bin_is_marked_active(self):
        result = analyze_dlmm_snapshot(make_snapshot())

        active_bins = [
            item.bin_id
            for item in result.bins
            if item.is_active
        ]

        self.assertEqual(active_bins, [0])

    def test_empty_bins_are_not_counted_as_non_empty(self):
        result = analyze_dlmm_snapshot(make_snapshot())

        self.assertEqual(result.non_empty_bin_count, 3)

    def test_concentration_metrics_are_bounded(self):
        result = analyze_dlmm_snapshot(make_snapshot())

        self.assertGreater(result.max_bin_value_share, 0)
        self.assertLessEqual(result.max_bin_value_share, 1)

        self.assertGreater(result.value_concentration_hhi, 0)
        self.assertLessEqual(result.value_concentration_hhi, 1)

        self.assertGreater(result.effective_liquidity_bin_count, 1)
        self.assertLessEqual(
            result.effective_liquidity_bin_count,
            result.non_empty_bin_count,
        )

    def test_all_bins_use_active_bin_reference_price(self):
        result = analyze_dlmm_snapshot(make_snapshot())
        reference = Decimal(str(result.active_bin.price_y_per_x))

        self.assertEqual(result.valuation_price_y_per_x, float(reference))
        self.assertEqual(
            result.bins[0].value_y_equivalent,
            Decimal("1") * reference,
        )
        self.assertEqual(
            result.bins[1].value_y_equivalent,
            Decimal("2"),
        )

    def test_empty_bins_do_not_affect_concentration(self):
        result = analyze_dlmm_snapshot(make_snapshot())

        self.assertEqual(result.non_empty_bin_count, 3)
        self.assertEqual(result.empty_bin_count, 2)

    def test_rejects_wrong_snapshot_type(self):
        with self.assertRaises(TypeError):
            analyze_dlmm_snapshot(None)


class TestDLMMPriceRangeAnalysis(unittest.TestCase):

    def test_includes_price_boundaries(self):
        snapshot = make_snapshot()
        active_price = snapshot.bins[2].price_y_per_x

        result = analyze_dlmm_price_range(
            snapshot,
            active_price,
            active_price,
        )

        self.assertEqual(result.bin_count, 1)
        self.assertEqual(result.bins[0].bin_id, 0)
        self.assertEqual(result.total_x, Decimal("2"))
        self.assertEqual(result.total_y, Decimal("1"))

    def test_selects_multiple_bins(self):
        snapshot = make_snapshot()

        result = analyze_dlmm_price_range(
            snapshot,
            snapshot.bins[0].price_y_per_x,
            snapshot.bins[2].price_y_per_x,
        )

        self.assertEqual(result.bin_count, 3)
        self.assertEqual(result.non_empty_bin_count, 3)
        self.assertEqual(result.total_x, Decimal("3"))
        self.assertEqual(result.total_y, Decimal("3"))

    def test_empty_price_range_returns_zero_totals(self):
        result = analyze_dlmm_price_range(
            make_snapshot(),
            1000,
            2000,
        )

        self.assertEqual(result.bin_count, 0)
        self.assertEqual(result.non_empty_bin_count, 0)
        self.assertEqual(result.total_x, Decimal("0"))
        self.assertEqual(result.total_y, Decimal("0"))
        self.assertEqual(result.total_value_y_equivalent, Decimal("0"))
        self.assertEqual(result.share_of_snapshot_value, 0.0)

    def test_price_range_share_is_bounded(self):
        snapshot = make_snapshot()

        result = analyze_dlmm_price_range(
            snapshot,
            snapshot.bins[0].price_y_per_x,
            snapshot.bins[2].price_y_per_x,
        )

        self.assertGreater(result.share_of_snapshot_value, 0)
        self.assertLessEqual(result.share_of_snapshot_value, 1)

    def test_rejects_non_positive_price(self):
        for lower, upper in ((0, 10), (-1, 10), (10, 0)):
            with self.subTest(lower=lower, upper=upper):
                with self.assertRaises(ValueError):
                    analyze_dlmm_price_range(
                        make_snapshot(),
                        lower,
                        upper,
                    )

    def test_rejects_non_finite_price(self):
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    analyze_dlmm_price_range(
                        make_snapshot(),
                        value,
                        100,
                    )

    def test_rejects_extremely_large_integer_price(self):
        with self.assertRaises(ValueError):
            analyze_dlmm_price_range(
                make_snapshot(),
                10**400,
                10**401,
            )

    def test_rejects_reversed_range(self):
        with self.assertRaisesRegex(ValueError, "lower_price"):
            analyze_dlmm_price_range(
                make_snapshot(),
                100,
                50,
            )

    def test_rejects_wrong_snapshot_type(self):
        with self.assertRaises(TypeError):
            analyze_dlmm_price_range(None, 1, 2)


class TestDLMMPriceDepthAnalysis(unittest.TestCase):

    def test_exclusive_buckets_partition_all_bins(self):
        snapshot = make_snapshot()
        reference = snapshot.bins[2].price_y_per_x

        result = analyze_dlmm_price_depth(snapshot, reference)

        grouped_ids = (
            [item.bin_id for item in result.below.bins]
            + [item.bin_id for item in result.at.bins]
            + [item.bin_id for item in result.above.bins]
        )
        self.assertCountEqual(
            grouped_ids,
            [item.bin_id for item in snapshot.bins],
        )
        self.assertEqual(len(grouped_ids), len(set(grouped_ids)))

    def test_reference_price_bin_is_in_at_and_both_cumulative_buckets(self):
        snapshot = make_snapshot()
        reference = snapshot.bins[2].price_y_per_x

        result = analyze_dlmm_price_depth(snapshot, reference)

        self.assertEqual(
            [item.bin_id for item in result.at.bins],
            [snapshot.active_bin_id],
        )
        self.assertIn(snapshot.active_bin_id, [
            item.bin_id for item in result.at_or_below.bins
        ])
        self.assertIn(snapshot.active_bin_id, [
            item.bin_id for item in result.at_or_above.bins
        ])

    def test_cumulative_buckets_include_the_correct_exclusive_groups(self):
        snapshot = make_snapshot()
        reference = snapshot.bins[2].price_y_per_x

        result = analyze_dlmm_price_depth(snapshot, reference)

        self.assertCountEqual(
            [item.bin_id for item in result.at_or_below.bins],
            [item.bin_id for item in result.below.bins + result.at.bins],
        )
        self.assertCountEqual(
            [item.bin_id for item in result.at_or_above.bins],
            [item.bin_id for item in result.at.bins + result.above.bins],
        )

    def test_exclusive_bucket_token_totals_reconcile_with_snapshot(self):
        snapshot = make_snapshot()
        reference = snapshot.bins[2].price_y_per_x

        result = analyze_dlmm_price_depth(snapshot, reference)
        full = analyze_dlmm_snapshot(snapshot)

        self.assertEqual(
            result.below.total_x + result.at.total_x + result.above.total_x,
            full.total_x,
        )
        self.assertEqual(
            result.below.total_y + result.at.total_y + result.above.total_y,
            full.total_y,
        )

    def test_exclusive_bucket_values_reconcile_with_snapshot(self):
        snapshot = make_snapshot()
        reference = snapshot.bins[2].price_y_per_x

        result = analyze_dlmm_price_depth(snapshot, reference)
        full = analyze_dlmm_snapshot(snapshot)

        self.assertEqual(
            result.below.total_value_y_equivalent
            + result.at.total_value_y_equivalent
            + result.above.total_value_y_equivalent,
            full.total_value_y_equivalent,
        )

    def test_bucket_totals_keep_token_quantities_separate(self):
        snapshot = make_snapshot()
        reference = snapshot.bins[2].price_y_per_x

        result = analyze_dlmm_price_depth(snapshot, reference)

        self.assertEqual(result.below.total_x, Decimal("1"))
        self.assertEqual(result.below.total_y, Decimal("2"))
        self.assertEqual(result.at.total_x, Decimal("2"))
        self.assertEqual(result.at.total_y, Decimal("1"))

    def test_all_buckets_use_active_bin_valuation_price(self):
        snapshot = make_snapshot()
        reference = snapshot.bins[2].price_y_per_x

        result = analyze_dlmm_price_depth(snapshot, reference)

        self.assertEqual(
            result.valuation_price_y_per_x,
            snapshot.bins[2].price_y_per_x,
        )
        self.assertEqual(
            result.below.total_value_y_equivalent,
            Decimal("1") * Decimal(str(reference)) + Decimal("2"),
        )

    def test_empty_bins_are_counted_but_not_non_empty(self):
        snapshot = make_snapshot()
        reference = snapshot.bins[2].price_y_per_x

        result = analyze_dlmm_price_depth(snapshot, reference)

        self.assertGreater(result.above.bin_count, 0)
        self.assertEqual(result.above.non_empty_bin_count, 0)

    def test_reference_below_all_bins(self):
        snapshot = make_snapshot()

        result = analyze_dlmm_price_depth(snapshot, 1)

        self.assertEqual(result.below.bin_count, 0)
        self.assertEqual(result.at.bin_count, 0)
        self.assertEqual(result.above.bin_count, len(snapshot.bins))
        self.assertEqual(
            result.at_or_above.bin_count,
            len(snapshot.bins),
        )

    def test_reference_above_all_bins(self):
        snapshot = make_snapshot()

        result = analyze_dlmm_price_depth(snapshot, 1000)

        self.assertEqual(result.below.bin_count, len(snapshot.bins))
        self.assertEqual(result.at.bin_count, 0)
        self.assertEqual(result.above.bin_count, 0)
        self.assertEqual(
            result.at_or_below.bin_count,
            len(snapshot.bins),
        )

    def test_rejects_invalid_reference_prices(self):
        snapshot = make_snapshot()

        for value in (
            0,
            -1,
            float("nan"),
            float("inf"),
            float("-inf"),
            True,
            "70",
            10**400,
        ):
            with self.subTest(value=repr(value)):
                with self.assertRaises(ValueError):
                    analyze_dlmm_price_depth(snapshot, value)

    def test_rejects_wrong_snapshot_type(self):
        with self.assertRaises(TypeError):
            analyze_dlmm_price_depth(None, 70)


class TestDLMMAnalysisPrecision(unittest.TestCase):

    def test_preserves_large_raw_amounts(self):
        raw = "1234567890123456789012345678901234567890"

        snapshot = DLMMBinsSnapshot(
            pool_id="PrecisionPool",
            token_x_address="TokenX",
            token_y_address="TokenY",
            token_x_decimals=9,
            token_y_decimals=6,
            active_bin_id=0,
            bin_step_bps=4,
            bins=(
                DLMMBin(
                    bin_id=0,
                    price_y_per_x=70,
                    amount_x_raw=raw,
                    amount_y_raw="0",
                ),
            ),
            observed_at=1_800_000_000,
        )

        result = analyze_dlmm_snapshot(snapshot)

        expected = decimal_from_raw(raw, 9)

        self.assertEqual(result.total_x, expected)
        self.assertEqual(result.bins[0].amount_x, expected)

    def test_large_amounts_sum_without_rounding(self):
        raw = "1234567890123456789012345678901234567890"
        doubled_raw = str(int(raw) * 2)

        snapshot = DLMMBinsSnapshot(
            pool_id="PrecisionPool",
            token_x_address="TokenX",
            token_y_address="TokenY",
            token_x_decimals=9,
            token_y_decimals=6,
            active_bin_id=0,
            bin_step_bps=4,
            bins=(
                DLMMBin(
                    bin_id=0,
                    price_y_per_x=70,
                    amount_x_raw=raw,
                    amount_y_raw="0",
                ),
                DLMMBin(
                    bin_id=1,
                    price_y_per_x=70.028,
                    amount_x_raw=raw,
                    amount_y_raw="0",
                ),
            ),
            observed_at=1_800_000_000,
        )

        result = analyze_dlmm_snapshot(snapshot)

        self.assertEqual(
            result.total_x,
            decimal_from_raw(doubled_raw, 9),
        )


if __name__ == "__main__":
    unittest.main()
