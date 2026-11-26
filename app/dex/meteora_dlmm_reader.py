"""Read-only Python adapter for the Meteora DLMM Node.js reader."""

from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path

from app.dex.dlmm_data import DLMMBinsSnapshot


class DLMMReaderError(RuntimeError):
    """Raised when the external Meteora DLMM reader fails."""


_READER_DIR = (
    Path(__file__).resolve().parents[2]
    / "tools"
    / "meteora-dlmm-reader"
)


def _validate_window(value: int, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{field} must be a non-negative integer")


def read_dlmm_bins(
    pool_address: str,
    bins_left: int = 10,
    bins_right: int = 10,
    timeout_seconds: float = 30.0,
) -> DLMMBinsSnapshot:
    """Read a pool's bin window through the Node.js SDK adapter.

    The function is read-only. It does not sign transactions or move funds.
    """

    if not isinstance(pool_address, str) or not pool_address.strip():
        raise ValueError("pool_address must be a non-empty string")

    _validate_window(bins_left, "bins_left")
    _validate_window(bins_right, "bins_right")

    if (
        isinstance(timeout_seconds, bool)
        or not isinstance(timeout_seconds, (int, float))
        or not math.isfinite(timeout_seconds)
        or timeout_seconds <= 0
    ):
        raise ValueError("timeout_seconds must be a positive finite number")

    if not _READER_DIR.is_dir():
        raise DLMMReaderError(
            f"Meteora reader directory not found: {_READER_DIR}"
        )

    command = [
        "npm",
        "run",
        "--silent",
        "read-bins",
        "--",
        pool_address.strip(),
        str(bins_left),
        str(bins_right),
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
        raise DLMMReaderError(
            "Could not start the Meteora reader. Is npm installed?"
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise DLMMReaderError(
            f"Meteora reader timed out after {timeout_seconds} seconds"
        ) from exc
    except OSError as exc:
        raise DLMMReaderError(
            f"Could not execute the Meteora reader: {exc}"
        ) from exc

    if result.returncode != 0:
        detail = result.stderr.strip() or "No diagnostic output."
        raise DLMMReaderError(
            f"Meteora reader exited with code {result.returncode}: {detail}"
        )

    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise DLMMReaderError(
            "Meteora reader returned invalid JSON."
        ) from exc

    if not isinstance(payload, dict):
        raise DLMMReaderError(
            "Meteora reader JSON output must be an object."
        )

    try:
        return DLMMBinsSnapshot.from_dict(payload)
    except (TypeError, ValueError) as exc:
        raise DLMMReaderError(
            f"Meteora reader returned an invalid DLMM snapshot: {exc}"
        ) from exc
