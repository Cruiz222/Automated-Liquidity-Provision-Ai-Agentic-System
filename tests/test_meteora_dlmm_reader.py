"""Tests for the Python-to-Node.js Meteora DLMM adapter."""

import json
import subprocess
import unittest
from unittest.mock import patch

from app.dex.dlmm_data import DLMMBinsSnapshot
from app.dex.meteora_dlmm_reader import (
    DLMMReaderError,
    read_dlmm_bins,
)


def valid_payload():
    return {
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


def completed_process(stdout="", stderr="", returncode=0):
    return subprocess.CompletedProcess(
        args=["npm"],
        returncode=returncode,
        stdout=stdout,
        stderr=stderr,
    )


class TestReadDLMMLBins(unittest.TestCase):

    @patch("app.dex.meteora_dlmm_reader.subprocess.run")
    def test_returns_validated_snapshot(self, mock_run):
        mock_run.return_value = completed_process(
            stdout=json.dumps(valid_payload())
        )

        snapshot = read_dlmm_bins("ExamplePool", 10, 10)

        self.assertIsInstance(snapshot, DLMMBinsSnapshot)
        self.assertEqual(snapshot.pool_id, "ExamplePool")
        self.assertEqual(len(snapshot.bins), 2)
        self.assertEqual(snapshot.bins[0].amount_x_raw, "1000000000")

        command = mock_run.call_args.args[0]
        self.assertEqual(
            command,
            ["npm", "run", "--silent", "read-bins", "--", "ExamplePool", "10", "10"],
        )
        self.assertEqual(mock_run.call_args.kwargs["timeout"], 30.0)
        self.assertTrue(mock_run.call_args.kwargs["capture_output"])
        self.assertTrue(mock_run.call_args.kwargs["text"])

    @patch("app.dex.meteora_dlmm_reader.subprocess.run")
    def test_surfaces_reader_failure(self, mock_run):
        mock_run.return_value = completed_process(
            stderr="RPC connection failed",
            returncode=1,
        )

        with self.assertRaisesRegex(DLMMReaderError, "RPC connection failed"):
            read_dlmm_bins("ExamplePool")

    @patch("app.dex.meteora_dlmm_reader.subprocess.run")
    def test_rejects_invalid_json(self, mock_run):
        mock_run.return_value = completed_process(stdout="not-json")

        with self.assertRaisesRegex(DLMMReaderError, "invalid JSON"):
            read_dlmm_bins("ExamplePool")

    @patch("app.dex.meteora_dlmm_reader.subprocess.run")
    def test_rejects_invalid_snapshot(self, mock_run):
        payload = valid_payload()
        payload["active_bin_id"] = 999
        mock_run.return_value = completed_process(
            stdout=json.dumps(payload)
        )

        with self.assertRaisesRegex(DLMMReaderError, "invalid DLMM snapshot"):
            read_dlmm_bins("ExamplePool")

    @patch("app.dex.meteora_dlmm_reader.subprocess.run")
    def test_handles_timeout(self, mock_run):
        mock_run.side_effect = subprocess.TimeoutExpired(
            cmd=["npm"],
            timeout=30,
        )

        with self.assertRaisesRegex(DLMMReaderError, "timed out"):
            read_dlmm_bins("ExamplePool")

    @patch("app.dex.meteora_dlmm_reader.subprocess.run")
    def test_handles_missing_npm(self, mock_run):
        mock_run.side_effect = FileNotFoundError("npm")

        with self.assertRaisesRegex(DLMMReaderError, "npm installed"):
            read_dlmm_bins("ExamplePool")

    def test_rejects_invalid_arguments_before_execution(self):
        invalid_calls = [
            ("", 10, 10),
            ("ExamplePool", -1, 10),
            ("ExamplePool", 10, -1),
            ("ExamplePool", True, 10),
        ]

        for pool, left, right in invalid_calls:
            with self.subTest(pool=pool, left=left, right=right):
                with self.assertRaises(ValueError):
                    read_dlmm_bins(pool, left, right)

        with self.assertRaises(ValueError):
            read_dlmm_bins("ExamplePool", timeout_seconds=0)


if __name__ == "__main__":
    unittest.main()
