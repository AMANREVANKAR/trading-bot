"""
Binance Futures Testnet HTTP client.

Handles all transport-level concerns:
    • HMAC-SHA256 request signing
    • Timestamp injection
    • HTTP communication via ``requests``
    • Custom exception hierarchy for callers to handle

This module intentionally knows **nothing** about order semantics — it just
sends signed requests and returns raw JSON responses.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import time
from typing import Any, Protocol
from urllib.parse import urlencode

import requests

from config import (
    ALGO_ORDER_ENDPOINT,
    BASE_URL,
    ORDER_ENDPOINT,
    RECV_WINDOW,
    REQUEST_TIMEOUT_SECONDS,
    get_api_key,
    get_api_secret,
)

PING_ENDPOINT: str = "/fapi/v1/ping"
ACCOUNT_ENDPOINT: str = "/fapi/v2/account"

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Custom exceptions
# ---------------------------------------------------------------------------


class APIError(Exception):
    """Raised when Binance returns a non-2xx response with an error payload."""

    def __init__(self, code: int, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(f"Binance API error {code}: {message}")


class NetworkError(Exception):
    """Raised when the HTTP request itself fails (timeout, DNS, etc.)."""


class AuthenticationError(APIError):
    """Raised for authentication / signature-related API errors (codes -2014, -2015)."""


# ---------------------------------------------------------------------------
# Abstract interface for Dependency Inversion
# ---------------------------------------------------------------------------


class FuturesClient(Protocol):
    """
    Protocol that ``OrderManager`` depends on.

    Any object that implements ``place_order`` and ``place_algo_order``
    satisfies this contract, making the order layer testable with stubs.
    """

    def place_order(self, params: dict[str, Any]) -> dict[str, Any]: ...

    def place_algo_order(self, params: dict[str, Any]) -> dict[str, Any]: ...


# ---------------------------------------------------------------------------
# Concrete client
# ---------------------------------------------------------------------------


class BinanceFuturesClient:
    """
    Authenticated HTTP client for the Binance USDT-M Futures Testnet.

    Args:
        api_key:    Override for the API key (defaults to env var).
        api_secret: Override for the API secret (defaults to env var).
        base_url:   Override for the base URL (useful for testing).
    """

    def __init__(
        self,
        api_key: str | None = None,
        api_secret: str | None = None,
        base_url: str = BASE_URL,
    ) -> None:
        self._api_key: str = api_key or get_api_key()
        self._api_secret: str = api_secret or get_api_secret()
        self._base_url: str = base_url.rstrip("/")
        self._session: requests.Session = self._build_session()

    # -- Public API ---------------------------------------------------------

    def test_connectivity(self) -> bool:
        """
        Ping the Binance Futures server to verify network connectivity.

        Returns:
            ``True`` if the server responds successfully.

        Raises:
            NetworkError: If the server is unreachable.
        """
        url = f"{self._base_url}{PING_ENDPOINT}"
        try:
            response = self._session.get(url, timeout=REQUEST_TIMEOUT_SECONDS)
            response.raise_for_status()
            logger.info("Server ping successful.")
            return True
        except requests.RequestException as exc:
            raise NetworkError(f"Cannot reach Binance server: {exc}") from exc

    def test_api_key(self) -> dict[str, Any]:
        """
        Call the account endpoint to verify API key and signature are valid.

        Returns:
            Parsed account information dict on success.

        Raises:
            AuthenticationError: If the API key or signature is invalid.
            APIError:            On other Binance errors.
            NetworkError:        On connectivity failures.
        """
        url = f"{self._base_url}{ACCOUNT_ENDPOINT}"
        signed_params = self._sign({})
        logger.debug("Testing API key against %s", url)

        try:
            response = self._session.get(
                url,
                params=signed_params,
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
        except requests.RequestException as exc:
            raise NetworkError(f"Request to Binance failed: {exc}") from exc

        return self._handle_response(response)

    def place_order(self, params: dict[str, Any]) -> dict[str, Any]:
        """
        Send a signed POST to the standard order endpoint (``/fapi/v1/order``).

        Used for MARKET and LIMIT orders.

        Args:
            params: Order parameters (symbol, side, type, quantity, etc.).

        Returns:
            Parsed JSON response from Binance.

        Raises:
            AuthenticationError: On signature or API-key issues.
            APIError:            On any other Binance error response.
            NetworkError:        On connectivity failures.
        """
        return self._signed_post(ORDER_ENDPOINT, params)

    def place_algo_order(self, params: dict[str, Any]) -> dict[str, Any]:
        """
        Send a signed POST to the algo order endpoint (``/fapi/v1/algoOrder``).

        Required since Dec 2025 for conditional order types:
        STOP, STOP_MARKET, TAKE_PROFIT, TAKE_PROFIT_MARKET, TRAILING_STOP_MARKET.

        Args:
            params: Algo order parameters (must include ``algoType``).

        Returns:
            Parsed JSON response from Binance.

        Raises:
            AuthenticationError: On signature or API-key issues.
            APIError:            On any other Binance error response.
            NetworkError:        On connectivity failures.
        """
        return self._signed_post(ALGO_ORDER_ENDPOINT, params)

    # -- Internals ----------------------------------------------------------

    def _signed_post(self, endpoint: str, params: dict[str, Any]) -> dict[str, Any]:
        """
        Send a signed POST request to the given endpoint.

        Args:
            endpoint: The API path (e.g. ``/fapi/v1/order``).
            params:   Unsigned request parameters.

        Returns:
            Parsed JSON response.
        """
        url = f"{self._base_url}{endpoint}"
        signed_params = self._sign(params)

        logger.debug("Outgoing request: POST %s | params=%s", url, self._sanitize(signed_params))

        try:
            response = self._session.post(
                url,
                data=signed_params,
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
        except requests.RequestException as exc:
            logger.error("Network failure: %s", exc)
            raise NetworkError(f"Request to Binance failed: {exc}") from exc

        return self._handle_response(response)

    # -- Internals ----------------------------------------------------------

    def _build_session(self) -> requests.Session:
        """Create a ``requests.Session`` with the API-key header pre-set."""
        session = requests.Session()
        session.headers.update({
            "X-MBX-APIKEY": self._api_key,
        })
        return session

    def _sign(self, params: dict[str, Any]) -> dict[str, Any]:
        """
        Inject ``timestamp``, ``recvWindow``, and HMAC-SHA256 ``signature``.

        Args:
            params: The unsigned query parameters.

        Returns:
            A new dict that includes the cryptographic signature.
        """
        signed = {**params}
        signed["timestamp"] = int(time.time() * 1000)
        signed["recvWindow"] = RECV_WINDOW

        query_string = urlencode(signed)
        signature = hmac.new(
            self._api_secret.encode("utf-8"),
            query_string.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

        signed["signature"] = signature
        return signed

    def _handle_response(self, response: requests.Response) -> dict[str, Any]:
        """
        Parse a Binance response, raising typed exceptions on errors.

        Args:
            response: The raw HTTP response.

        Returns:
            Parsed JSON body on success.

        Raises:
            AuthenticationError: For codes -2014 and -2015.
            APIError:            For all other error codes.
        """
        data: dict[str, Any] = response.json()
        logger.debug("Response [%d]: %s", response.status_code, data)

        if response.status_code >= 400:
            code = data.get("code", response.status_code)
            msg = data.get("msg", "Unknown error")
            logger.error("API error %s: %s", code, msg)

            if code in (-2014, -2015):
                raise AuthenticationError(code, msg)
            raise APIError(code, msg)

        return data

    @staticmethod
    def _sanitize(params: dict[str, Any]) -> dict[str, Any]:
        """
        Return a copy of *params* with sensitive fields masked.

        Used exclusively for logging — the ``signature`` value is replaced
        with ``"***"`` so secrets never appear in log output.
        """
        safe = {**params}
        if "signature" in safe:
            safe["signature"] = "***"
        return safe
