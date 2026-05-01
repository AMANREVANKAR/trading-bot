"""
Order placement business logic.

This module sits between the CLI and the HTTP client.  It builds order
payloads, dispatches to the correct handler based on order type, and parses
raw API responses into clean Pydantic models.

Adding a new order type is a two-step process:
    1. Write a ``_build_<type>_params`` method.
    2. Register it in ``_DISPATCH``.

No existing code needs to change — Open/Closed principle.
"""

from __future__ import annotations

import logging
from typing import Any, Callable

from pydantic import BaseModel, Field

from bot.client import FuturesClient
from config import OrderType

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------


class OrderRequest(BaseModel):
    """
    Validated, ready-to-dispatch order request.

    Attributes:
        symbol:     Trading pair (e.g. ``BTCUSDT``).
        side:       ``BUY`` or ``SELL``.
        order_type: Binance order type value (``MARKET``, ``LIMIT``, ``STOP``).
        quantity:   Positive quantity to trade.
        price:      Limit price (required for LIMIT and STOP).
        stop_price: Trigger price (required for STOP).
    """

    symbol: str
    side: str
    order_type: str
    quantity: float
    price: float | None = None
    stop_price: float | None = None


class OrderResponse(BaseModel):
    """
    Normalized response returned to the caller after a successful placement.

    Fields map to the most commonly needed values from the Binance response.
    """

    order_id: int = Field(alias="orderId")
    status: str
    executed_qty: str = Field(alias="executedQty")
    avg_price: str = Field(alias="avgPrice")
    symbol: str
    side: str
    order_type: str = Field(alias="type")

    model_config = {"populate_by_name": True}


# ---------------------------------------------------------------------------
# Order manager
# ---------------------------------------------------------------------------


class OrderManager:
    """
    High-level order placement facade.

    Uses a dispatcher pattern so new order types can be added without
    touching existing handler methods.

    Args:
        client: Any object satisfying the ``FuturesClient`` protocol.
    """

    # Order types that must go through the algo endpoint (since Dec 2025).
    _ALGO_ORDER_TYPES: set[str] = {OrderType.STOP_LIMIT.value}

    def __init__(self, client: FuturesClient) -> None:
        self._client = client

        # Dispatcher: maps Binance order-type value → param builder.
        self._dispatch: dict[str, Callable[..., dict[str, Any]]] = {
            OrderType.MARKET.value: self._build_market_params,
            OrderType.LIMIT.value: self._build_limit_params,
            OrderType.STOP_LIMIT.value: self._build_stop_limit_params,
        }

    # -- Public API ---------------------------------------------------------

    def place_order(self, request: OrderRequest) -> OrderResponse:
        """
        Route an ``OrderRequest`` to the correct handler and execute it.

        Args:
            request: A fully validated order request.

        Returns:
            An ``OrderResponse`` with the key fields from Binance's reply.

        Raises:
            ValueError: If the order type has no registered handler.
            APIError / NetworkError / AuthenticationError:
                Propagated from the client layer.
        """
        builder = self._dispatch.get(request.order_type)
        if builder is None:
            raise ValueError(
                f"No handler registered for order type '{request.order_type}'."
            )

        params = builder(request)
        logger.info(
            "Placing %s %s order for %.6f %s",
            request.side,
            request.order_type,
            request.quantity,
            request.symbol,
        )

        # Route conditional orders to the algo endpoint.
        if request.order_type in self._ALGO_ORDER_TYPES:
            raw = self._client.place_algo_order(params)
            return self._parse_algo_response(raw, request)

        raw = self._client.place_order(params)
        return self._parse_response(raw)

    def place_market_order(
        self,
        symbol: str,
        side: str,
        quantity: float,
    ) -> OrderResponse:
        """
        Convenience wrapper: place a MARKET order.

        Args:
            symbol:   Trading pair (e.g. ``BTCUSDT``).
            side:     ``BUY`` or ``SELL``.
            quantity: Amount to trade.

        Returns:
            Parsed ``OrderResponse``.
        """
        request = OrderRequest(
            symbol=symbol,
            side=side,
            order_type=OrderType.MARKET.value,
            quantity=quantity,
        )
        return self.place_order(request)

    def place_limit_order(
        self,
        symbol: str,
        side: str,
        quantity: float,
        price: float,
    ) -> OrderResponse:
        """
        Convenience wrapper: place a LIMIT order.

        Args:
            symbol:   Trading pair.
            side:     ``BUY`` or ``SELL``.
            quantity: Amount to trade.
            price:    Limit price.

        Returns:
            Parsed ``OrderResponse``.
        """
        request = OrderRequest(
            symbol=symbol,
            side=side,
            order_type=OrderType.LIMIT.value,
            quantity=quantity,
            price=price,
        )
        return self.place_order(request)

    def place_stop_limit_order(
        self,
        symbol: str,
        side: str,
        quantity: float,
        price: float,
        stop_price: float,
    ) -> OrderResponse:
        """
        Convenience wrapper: place a STOP-LIMIT order.

        Args:
            symbol:     Trading pair.
            side:       ``BUY`` or ``SELL``.
            quantity:   Amount to trade.
            price:      Limit price (execution price once triggered).
            stop_price: Trigger price.

        Returns:
            Parsed ``OrderResponse``.
        """
        request = OrderRequest(
            symbol=symbol,
            side=side,
            order_type=OrderType.STOP_LIMIT.value,
            quantity=quantity,
            price=price,
            stop_price=stop_price,
        )
        return self.place_order(request)

    # -- Param builders (private) -------------------------------------------

    @staticmethod
    def _build_market_params(request: OrderRequest) -> dict[str, Any]:
        """Build query params for a MARKET order."""
        return {
            "symbol": request.symbol,
            "side": request.side,
            "type": request.order_type,
            "quantity": request.quantity,
        }

    @staticmethod
    def _build_limit_params(request: OrderRequest) -> dict[str, Any]:
        """Build query params for a LIMIT order."""
        return {
            "symbol": request.symbol,
            "side": request.side,
            "type": request.order_type,
            "quantity": request.quantity,
            "price": request.price,
            "timeInForce": "GTC",
        }

    @staticmethod
    def _build_stop_limit_params(request: OrderRequest) -> dict[str, Any]:
        """Build params for a STOP (stop-limit) order via the algo endpoint."""
        return {
            "algoType": "CONDITIONAL",
            "symbol": request.symbol,
            "side": request.side,
            "type": request.order_type,
            "quantity": request.quantity,
            "price": request.price,
            "triggerPrice": request.stop_price,
            "timeInForce": "GTC",
        }

    @staticmethod
    def _parse_response(raw: dict[str, Any]) -> OrderResponse:
        """
        Parse the raw Binance JSON response into an ``OrderResponse``.

        Args:
            raw: The JSON dict from the standard ``/fapi/v1/order`` endpoint.

        Returns:
            A validated ``OrderResponse`` Pydantic model.
        """
        return OrderResponse.model_validate(raw)

    @staticmethod
    def _parse_algo_response(
        raw: dict[str, Any],
        request: OrderRequest,
    ) -> OrderResponse:
        """
        Parse the algo endpoint response into an ``OrderResponse``.

        The ``/fapi/v1/algoOrder`` endpoint returns a different shape
        (``algoId`` instead of ``orderId``, fewer fields).  This method
        normalizes it into the same ``OrderResponse`` model.

        Args:
            raw:     The JSON dict from the algo endpoint.
            request: The original order request (used to fill missing fields).

        Returns:
            A normalized ``OrderResponse``.
        """
        return OrderResponse(
            order_id=raw.get("algoId", 0),
            status=raw.get("status", "NEW"),
            executed_qty=str(raw.get("executedQty", "0")),
            avg_price=str(raw.get("avgPrice", "0")),
            symbol=raw.get("symbol", request.symbol),
            side=raw.get("side", request.side),
            order_type=raw.get("type", request.order_type),
        )
