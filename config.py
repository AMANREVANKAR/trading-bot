"""
Configuration module for the trading bot.

Centralizes all constants, enumerations, and environment variable loading.
All configurable values live here — no magic strings scattered across the codebase.
"""

import os
from enum import Enum
from pathlib import Path

from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Environment loading
# ---------------------------------------------------------------------------

load_dotenv()


def get_api_key() -> str:
    """
    Retrieve the Binance API key from environment variables.

    Returns:
        The API key string.

    Raises:
        EnvironmentError: If the key is not set or is still the placeholder.
    """
    key = os.getenv("BINANCE_API_KEY", "")
    if not key or key == "your_testnet_api_key_here":
        raise EnvironmentError(
            "BINANCE_API_KEY is not set. "
            "Copy .env.example to .env and fill in your testnet credentials."
        )
    return key


def get_api_secret() -> str:
    """
    Retrieve the Binance API secret from environment variables.

    Returns:
        The API secret string.

    Raises:
        EnvironmentError: If the secret is not set or is still the placeholder.
    """
    secret = os.getenv("BINANCE_API_SECRET", "")
    if not secret or secret == "your_testnet_api_secret_here":
        raise EnvironmentError(
            "BINANCE_API_SECRET is not set. "
            "Copy .env.example to .env and fill in your testnet credentials."
        )
    return secret


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------


class OrderSide(str, Enum):
    """Valid order sides for futures trading."""

    BUY = "BUY"
    SELL = "SELL"


class OrderType(str, Enum):
    """Supported order types."""

    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP_LIMIT = "STOP"  # Binance Futures uses "STOP" for stop-limit orders


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

BASE_URL: str = "https://testnet.binancefuture.com"
ORDER_ENDPOINT: str = "/fapi/v1/order"
ALGO_ORDER_ENDPOINT: str = "/fapi/v1/algoOrder"

LOG_DIR: Path = Path(__file__).resolve().parent / "logs"
LOG_FILE: Path = LOG_DIR / "trading_bot.log"
LOG_MAX_BYTES: int = 5 * 1024 * 1024  # 5 MB per log file
LOG_BACKUP_COUNT: int = 3

REQUEST_TIMEOUT_SECONDS: int = 10
RECV_WINDOW: int = 5000  # milliseconds — server-side timestamp tolerance
