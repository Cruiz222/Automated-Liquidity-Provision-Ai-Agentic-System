"""Read-only Python adapter for Meteora DLMM swap quotes."""

from __future__ import annotations

import math
import re
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


class DLMMSwapQuoteError(RuntimeError):
    """Raised when the Meteora swap quote reader fails or returns invalid data."""


_READER_DIR = (
    Path(__file__).resolve().parents[2]
    / "tools"
    / "meteora-dlmm-reader"
)

_RAW_AMOUNT = re.compile(r"^\d+$")
_DECIMAL = re.compile(r"^\d+(?:\.\d+)?$")


def _positive_decimal(value: Any, field: str) -> None:
    if (
        not isinstance(value, str)
        or not _DECIMAL.fullmatch(value)
        or not math.isfinite(float(value))
        or float(value) <= 0
    ):
        raise ValueError(f"{field} must be a positive decimal string")


def _non_negative_decimal(value: Any, field: str) -> None:
    if (
        not isinstance(value, str)
        or not _DECIMAL.fullmatch(value)
        or not math.isfinite(float(value))
        or float(value) < 0
    ):
        raise ValueError(f"{field} must be a non-negative decimal string")


def _raw_amount(value: Any, field: str) -> None:
    if not isinstance(value, str) or not _RAW_AMOUNT.fullmatch(value):
        raise ValueError(f"{field} must be an unsigned integer string")


def _address(value: Any, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")


def _decimals(value: Any, field: str) -> None:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not 0 <= value <= 255
    ):
        raise ValueError(f"{field} must be an integer from 0 to 255")


@dataclass(frozen=True)
class MeteoraSwapQuote:
    """Validated quote returned by the Meteora DLMM SDK."""

    pool_address: str
    direction: str
    token_in_address: str
    token_out_address: str
    token_in_decimals: int
    token_out_decimals: int
    amount_in_requested_raw: str
    amount_in_consumed_raw: str
    amount_out_raw: str
    min_amount_out_raw: str
    fee_raw: str
    protocol_fee_raw: str
    fee_token_address: str
    fee_token_decimals: int
    effective_rate_out_per_in: str
    slippage_bps: int
    sdk_price_impact_percent: str
    end_price_human: str
    bin_array_addresses: tuple[str, ...]
    observed_at: float

    @classmethod
    def from_dict(
        cls,
        data: dict[str, Any],
        *,
        expected_pool: str,
        expected_direction: str,
        expected_amount_raw: str,
    ) -> "MeteoraSwapQuote":
        if not isinstance(data, dict):
            raise ValueError("quote response must be a JSON object")

        if data.get("schema") != "meteora_dlmm_swap_quote_v1":
            raise ValueError("unsupported swap quote schema")

        if data.get("source") != "meteora_dlmm_sdk":
            raise ValueError("unexpected swap quote source")

        if data.get("pool_address") != expected_pool:
            raise ValueError("quote pool does not match requested pool")

        if data.get("direction") != expected_direction:
            raise ValueError("quote direction does not match requested direction")

        if data.get("amount_in_requested_raw") != expected_amount_raw:
            raise ValueError("quote input amount does not match requested amount")

        for field in (
            "pool_address",
            "token_in_address",
            "token_out_address",
            "fee_token_address",
        ):
            _address(data.get(field), field)

        for field in (
            "amount_in_requested_raw",
            "amount_in_consumed_raw",
            "amount_out_raw",
            "min_amount_out_raw",
            "fee_raw",
            "protocol_fee_raw",
        ):
            _raw_amount(data.get(field), field)

        if data["amount_in_consumed_raw"] != expected_amount_raw:
            raise ValueError("quote did not consume the full requested input")

        if int(data["amount_out_raw"]) <= 0:
            raise ValueError("quoted output must be greater than zero")

        if int(data["min_amount_out_raw"]) <= 0:
            raise ValueError("minimum output must be greater than zero")

        if int(data["min_amount_out_raw"]) > int(data["amount_out_raw"]):
            raise ValueError("minimum output exceeds quoted output")

        for field in (
            "token_in_decimals",
            "token_out_decimals",
            "fee_token_decimals",
        ):
            _decimals(data.get(field), field)

        slippage = data.get("slippage_bps")
        if (
            isinstance(slippage, bool)
            or not isinstance(slippage, int)
            or not 0 <= slippage <= 9999
        ):
            raise ValueError("slippage_bps must be an integer from 0 to 9999")

        _positive_decimal(
            data.get("effective_rate_out_per_in"),
            "effective_rate_out_per_in",
        )
        _non_negative_decimal(
            data.get("sdk_price_impact_percent"),
            "sdk_price_impact_percent",
        )
        _positive_decimal(data.get("end_price_human"), "end_price_human")

        observed_at = data.get("observed_at")
        if (
            isinstance(observed_at, bool)
            or not isinstance(observed_at, (int, float))
            or not math.isfinite(observed_at)
            or observed_at <= 0
        ):
            raise ValueError("observed_at must be a positive finite timestamp")

        bin_arrays = data.get("bin_array_addresses")
        if (
            not isinstance(bin_arrays, list)
            or not all(
                isinstance(address, str) and address.strip()
                for address in bin_arrays
            )
        ):
            raise ValueError("bin_array_addresses must be a list of addresses")

        total_fee = int(data["fee_raw"]) + int(data["protocol_fee_raw"])
        fee_limit = (
            int(data["amount_in_requested_raw"])
            if data.get("fee_on_input") is True
            else int(data["amount_out_raw"])
        )
        if data.get("fee_on_input") not in (True, False):
            raise ValueError("fee_on_input must be a boolean")
        if total_fee > fee_limit:
            raise ValueError("trading fees exceed the relevant token amount")

        return cls(
            pool_address=data["pool_address"],
            direction=data["direction"],
            token_in_address=data["token_in_address"],
            token_out_address=data["token_out_address"],
            token_in_decimals=data["token_in_decimals"],
            token_out_decimals=data["token_out_decimals"],
            amount_in_requested_raw=data["amount_in_requested_raw"],
            amount_in_consumed_raw=data["amount_in_consumed_raw"],
            amount_out_raw=data["amount_out_raw"],
            min_amount_out_raw=data["min_amount_out_raw"],
            fee_raw=data["fee_raw"],
            protocol_fee_raw=data["protocol_fee_raw"],
            fee_token_address=data["fee_token_address"],
            fee_token_decimals=data["fee_token_decimals"],
            effective_rate_out_per_in=data["effective_rate_out_per_in"],
            slippage_bps=slippage,
            sdk_price_impact_percent=data["sdk_price_impact_percent"],
            end_price_human=data["end_price_human"],
            bin_array_addresses=tuple(bin_arrays),
            observed_at=float(observed_at),
        )

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-friendly representation."""
        result = asdict(self)
        result["bin_array_addresses"] = list(self.bin_array_addresses)
        return result


def quote_dlmm_swap(
    pool_address: str,
    direction: str,
    amount_in_raw: str | int,
    slippage_bps: int = 50,
    bin_array_count: int = 4,
    timeout_seconds: float = 30.0,
) -> MeteoraSwapQuote:
    """Request a read-only quote from the Meteora SDK CLI.

    This function does not sign, submit, or execute transactions.
    Amounts are supplied in the input token's smallest raw units.
    """

    if not isinstance(pool_address, str) or not pool_address.strip():
        raise ValueError("pool_address must be a non-empty string")

    if direction not in ("x-to-y", "y-to-x"):
        raise ValueError("direction must be x-to-y or y-to-x")

    if isinstance(amount_in_raw, bool):
        raise ValueError("amount_in_raw must be a positive integer")

    amount = str(amount_in_raw)
    if not _RAW_AMOUNT.fullmatch(amount) or int(amount) <= 0:
        raise ValueError("amount_in_raw must be a positive integer string")

    if (
        isinstance(slippage_bps, bool)
        or not isinstance(slippage_bps, int)
        or not 0 <= slippage_bps <= 9999
    ):
        raise ValueError("slippage_bps must be an integer from 0 to 9999")

    if (
        isinstance(bin_array_count, bool)
        or not isinstance(bin_array_count, int)
        or not 1 <= bin_array_count <= 32
    ):
        raise ValueError("bin_array_count must be an integer from 1 to 32")

    if (
        isinstance(timeout_seconds, bool)
        or not isinstance(timeout_seconds, (int, float))
        or not math.isfinite(timeout_seconds)
        or timeout_seconds <= 0
    ):
        raise ValueError("timeout_seconds must be a positive finite number")

    if not _READER_DIR.is_dir():
        raise DLMMSwapQuoteError(
            f"Meteora reader directory not found: {_READER_DIR}"
        )

    command = [
        "npm",
        "run",
        "--silent",
        "quote-swap",
        "--",
        pool_address.strip(),
        direction,
        amount,
        str(slippage_bps),
        str(bin_array_count),
    ]

    try:
        result = subprocess.run(
            command,
            cwd=_READER_DIR,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
    except FileNotFoundError as exc:
        raise DLMMSwapQuoteError(
            "Could not start the Meteora quote reader. Is npm installed?"
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise DLMMSwapQuoteError(
            f"Meteora quote reader timed out after {timeout_seconds} seconds"
        ) from exc
    except OSError as exc:
        raise DLMMSwapQuoteError(
            f"Could not execute the Meteora quote reader: {exc}"
        ) from exc

    if result.returncode != 0:
        detail = result.stderr.strip() or "No diagnostic output."
        raise DLMMSwapQuoteError(
            f"Meteora quote reader exited with code "
            f"{result.returncode}: {detail}"
        )

    import json

    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise DLMMSwapQuoteError(
            "Meteora quote reader returned invalid JSON."
        ) from exc

    try:
        return MeteoraSwapQuote.from_dict(
            payload,
            expected_pool=pool_address.strip(),
            expected_direction=direction,
            expected_amount_raw=amount,
        )
    except (TypeError, ValueError) as exc:
        raise DLMMSwapQuoteError(
            f"Meteora quote reader returned an invalid swap quote: {exc}"
        ) from exc
