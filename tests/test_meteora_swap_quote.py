"""Tests for the Python-to-Node.js Meteora swap quote adapter."""

import json
import subprocess
import unittest
from unittest.mock import patch

from app.dex.meteora_swap_quote import (
    DLMMSwapQuoteError,
    MeteoraSwapQuote,
    quote_dlmm_swap,
)


POOL = "ExamplePool"
TOKEN_X = "ExampleTokenX"
TOKEN_Y = "ExampleTokenY"
AMOUNT = "1000000000"


def valid_payload():
    return {
        "schema": "meteora_dlmm_swap_quote_v1",
        "source": "meteora_dlmm_sdk",
        "pool_address": POOL,
        "direction": "x-to-y",
        "token_in_address": TOKEN_X,
        "token_out_address": TOKEN_Y,
        "token_in_decimals": 9,
        "token_out_decimals": 6,
        "amount_in_requested_raw": AMOUNT,
        "amount_in_consumed_raw": AMOUNT,
        "amount_out_raw": "5000000",
        "fee_raw": "1000",
        "protocol_fee_raw": "100",
        "min_amount_out_raw": "4975000",
        "fee_token_address": TOKEN_X,
        "fee_token_decimals": 9,
        "effective_rate_out_per_in": "0.005",
        "slippage_bps": 50,
        "sdk_price_impact_percent": "0.12",
        "end_price_human": "5000",
        "end_price_base_token_address": TOKEN_X,
        "end_price_quote_token_address": TOKEN_Y,
        "end_price_unit": "quote_token_per_base_token",
        "fee_on_input": True,
        "bin_array_addresses": ["ExampleBinArray"],
        "observed_at": 1_800_000_000.0,
    }


def completed_process(stdout="", stderr="", returncode=0):
    return subprocess.CompletedProcess(
        args=["npm"],
        returncode=returncode,
        stdout=stdout,
        stderr=stderr,
    )


class TestQuoteDLMMSwap(unittest.TestCase):

    @patch("app.dex.meteora_swap_quote.subprocess.run")
    def test_returns_validated_quote(self, mock_run):
        mock_run.return_value = completed_process(
            stdout=json.dumps(valid_payload())
        )

        quote = quote_dlmm_swap(POOL, "x-to-y", AMOUNT)

        self.assertIsInstance(quote, MeteoraSwapQuote)
        self.assertEqual(quote.pool_address, POOL)
        self.assertEqual(quote.amount_in_consumed_raw, AMOUNT)
        self.assertEqual(quote.amount_out_raw, "5000000")
        self.assertEqual(quote.bin_array_addresses, ("ExampleBinArray",))

        command = mock_run.call_args.args[0]
        self.assertEqual(
            command,
            [
                "npm", "run", "--silent", "quote-swap", "--",
                POOL, "x-to-y", AMOUNT, "50", "4",
            ],
        )
        self.assertEqual(mock_run.call_args.kwargs["timeout"], 30.0)
        self.assertTrue(mock_run.call_args.kwargs["capture_output"])
        self.assertTrue(mock_run.call_args.kwargs["text"])

    @patch("app.dex.meteora_swap_quote.subprocess.run")
    def test_serializes_quote_to_dict(self, mock_run):
        mock_run.return_value = completed_process(
            stdout=json.dumps(valid_payload())
        )

        result = quote_dlmm_swap(POOL, "x-to-y", AMOUNT).to_dict()

        self.assertEqual(result["amount_out_raw"], "5000000")
        self.assertEqual(result["bin_array_addresses"], ["ExampleBinArray"])

    @patch("app.dex.meteora_swap_quote.subprocess.run")
    def test_rejects_wrong_pool(self, mock_run):
        payload = valid_payload()
        payload["pool_address"] = "DifferentPool"
        mock_run.return_value = completed_process(stdout=json.dumps(payload))

        with self.assertRaisesRegex(DLMMSwapQuoteError, "pool does not match"):
            quote_dlmm_swap(POOL, "x-to-y", AMOUNT)

    @patch("app.dex.meteora_swap_quote.subprocess.run")
    def test_rejects_wrong_direction(self, mock_run):
        payload = valid_payload()
        payload["direction"] = "y-to-x"
        mock_run.return_value = completed_process(stdout=json.dumps(payload))

        with self.assertRaisesRegex(DLMMSwapQuoteError, "direction does not match"):
            quote_dlmm_swap(POOL, "x-to-y", AMOUNT)

    @patch("app.dex.meteora_swap_quote.subprocess.run")
    def test_rejects_wrong_input_amount(self, mock_run):
        payload = valid_payload()
        payload["amount_in_requested_raw"] = "2000000000"
        mock_run.return_value = completed_process(stdout=json.dumps(payload))

        with self.assertRaisesRegex(DLMMSwapQuoteError, "input amount"):
            quote_dlmm_swap(POOL, "x-to-y", AMOUNT)

    @patch("app.dex.meteora_swap_quote.subprocess.run")
    def test_rejects_partial_fill(self, mock_run):
        payload = valid_payload()
        payload["amount_in_consumed_raw"] = "900000000"
        mock_run.return_value = completed_process(stdout=json.dumps(payload))

        with self.assertRaisesRegex(DLMMSwapQuoteError, "full requested input"):
            quote_dlmm_swap(POOL, "x-to-y", AMOUNT)

    @patch("app.dex.meteora_swap_quote.subprocess.run")
    def test_rejects_minimum_output_above_quote(self, mock_run):
        payload = valid_payload()
        payload["min_amount_out_raw"] = "6000000"
        mock_run.return_value = completed_process(stdout=json.dumps(payload))

        with self.assertRaisesRegex(DLMMSwapQuoteError, "minimum output"):
            quote_dlmm_swap(POOL, "x-to-y", AMOUNT)

    @patch("app.dex.meteora_swap_quote.subprocess.run")
    def test_rejects_invalid_json(self, mock_run):
        mock_run.return_value = completed_process(stdout="not-json")

        with self.assertRaisesRegex(DLMMSwapQuoteError, "invalid JSON"):
            quote_dlmm_swap(POOL, "x-to-y", AMOUNT)

    @patch("app.dex.meteora_swap_quote.subprocess.run")
    def test_surfaces_cli_failure(self, mock_run):
        mock_run.return_value = completed_process(
            stderr="RPC connection failed",
            returncode=1,
        )

        with self.assertRaisesRegex(DLMMSwapQuoteError, "RPC connection failed"):
            quote_dlmm_swap(POOL, "x-to-y", AMOUNT)

    @patch("app.dex.meteora_swap_quote.subprocess.run")
    def test_handles_timeout(self, mock_run):
        mock_run.side_effect = subprocess.TimeoutExpired(
            cmd=["npm"],
            timeout=30,
        )

        with self.assertRaisesRegex(DLMMSwapQuoteError, "timed out"):
            quote_dlmm_swap(POOL, "x-to-y", AMOUNT)

    @patch("app.dex.meteora_swap_quote.subprocess.run")
    def test_handles_missing_npm(self, mock_run):
        mock_run.side_effect = FileNotFoundError("npm")

        with self.assertRaisesRegex(DLMMSwapQuoteError, "npm installed"):
            quote_dlmm_swap(POOL, "x-to-y", AMOUNT)

    def test_rejects_invalid_arguments_before_execution(self):
        invalid_calls = [
            ("", "x-to-y", AMOUNT),
            (POOL, "invalid-direction", AMOUNT),
            (POOL, "x-to-y", "0"),
            (POOL, "x-to-y", "-1"),
            (POOL, "x-to-y", True),
        ]

        for pool, direction, amount in invalid_calls:
            with self.subTest(pool=pool, direction=direction, amount=amount):
                with self.assertRaises(ValueError):
                    quote_dlmm_swap(pool, direction, amount)

        with self.assertRaises(ValueError):
            quote_dlmm_swap(POOL, "x-to-y", AMOUNT, slippage_bps=10000)

        with self.assertRaises(ValueError):
            quote_dlmm_swap(POOL, "x-to-y", AMOUNT, bin_array_count=0)

        with self.assertRaises(ValueError):
            quote_dlmm_swap(POOL, "x-to-y", AMOUNT, timeout_seconds=0)


if __name__ == "__main__":
    unittest.main()
