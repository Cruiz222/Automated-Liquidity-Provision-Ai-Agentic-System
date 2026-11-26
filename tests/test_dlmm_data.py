from dataclasses import asdict
import unittest

from app.dex.dlmm_data import DLMMBin, DLMMBinsSnapshot


def make_snapshot(**overrides):
    data = {
        "pool_id": "ExamplePool",
        "token_x_address": "ExampleTokenX",
        "token_y_address": "ExampleTokenY",
        "token_x_decimals": 9,
        "token_y_decimals": 6,
        "active_bin_id": -1,
        "bin_step_bps": 4,
        "bins": [
            {
                "bin_id": -2,
                "price_y_per_x": 70.0,
                "amount_x_raw": "1000000000",
                "amount_y_raw": "0",
                "liquidity_supply_raw": "123456789",
            },
            {
                "bin_id": -1,
                "price_y_per_x": 70.028,
                "amount_x_raw": "0",
                "amount_y_raw": "2000000",
                "liquidity_supply_raw": None,
            },
        ],
        "observed_at": 1_800_000_000.0,
        "source": "meteora-sdk-solana-rpc",
    }
    data.update(overrides)

    # Convert typed bins to dictionaries, matching the JSON input contract.
    data["bins"] = [
        asdict(item) if isinstance(item, DLMMBin) else item
        for item in data["bins"]
    ]

    return DLMMBinsSnapshot.from_dict(data)


class TestDLMMBin(unittest.TestCase):

    def test_preserves_raw_amount_strings(self):
        item = DLMMBin(
            bin_id=1,
            price_y_per_x=70.0,
            amount_x_raw="123456789012345678901234567890",
            amount_y_raw="0",
        )
        self.assertEqual(
            item.amount_x_raw,
            "123456789012345678901234567890",
        )

    def test_rejects_invalid_raw_amounts(self):
        for value in ("-1", "1.5", "abc", 100):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    DLMMBin(1, 70.0, value, "0")


class TestDLMMBinsSnapshot(unittest.TestCase):

    def test_loads_valid_snapshot(self):
        snapshot = make_snapshot()
        self.assertEqual(snapshot.active_bin_id, -1)
        self.assertEqual(len(snapshot.bins), 2)

    def test_round_trip(self):
        snapshot = make_snapshot()
        restored = DLMMBinsSnapshot.from_dict(snapshot.to_dict())
        self.assertEqual(restored, snapshot)

    def test_rejects_missing_active_bin(self):
        with self.assertRaisesRegex(ValueError, "active_bin_id"):
            make_snapshot(active_bin_id=100)

    def test_rejects_duplicate_bin_ids(self):
        bins = [
            DLMMBin(-1, 70.0, "0", "0"),
            DLMMBin(-1, 70.028, "0", "0"),
        ]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            make_snapshot(bins=bins)

    def test_rejects_non_contiguous_bin_ids(self):
        bins = [
            DLMMBin(-2, 70.0, "0", "0"),
            DLMMBin(0, 70.0560112, "0", "0"),
        ]
        with self.assertRaisesRegex(ValueError, "contiguous"):
            make_snapshot(bins=bins)

    def test_rejects_incorrect_price_progression(self):
        bins = [
            DLMMBin(-2, 70.0, "0", "0"),
            DLMMBin(-1, 71.0, "0", "0"),
        ]
        with self.assertRaisesRegex(ValueError, "bin_step_bps"):
            make_snapshot(bins=bins)

    def test_rejects_empty_bins(self):
        with self.assertRaisesRegex(ValueError, "empty"):
            make_snapshot(bins=[])

    def test_rejects_invalid_decimals(self):
        with self.assertRaisesRegex(ValueError, "decimals"):
            make_snapshot(token_x_decimals=-1)

    def test_rejects_unknown_fields(self):
        with self.assertRaisesRegex(ValueError, "unknown"):
            make_snapshot(unexpected_field=True)


if __name__ == "__main__":
    unittest.main()
