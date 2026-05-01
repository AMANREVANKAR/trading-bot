"""
Input validation utilities for order parameters.

Every public function in this module either returns a sanitized value or raises
``ValidationError`` with a clear, human-readable message.  The CLI and order
layers depend on these validators — they should never perform ad-hoc checks
themselves.
"""

from config import OrderSide, OrderType


class ValidationError(Exception):
    """Raised when user-supplied input fails validation."""


def validate_symbol(symbol: str) -> str:
    """
    Validate and normalize a trading symbol.

    Args:
        symbol: Raw symbol string from user input (e.g. ``"btcusdt"``).

    Returns:
        Upper-cased symbol string (e.g. ``"BTCUSDT"``).

    Raises:
        ValidationError: If the symbol is empty or does not end with ``USDT``.
    """
    cleaned = symbol.strip().upper()
    if not cleaned:
        raise ValidationError("Symbol cannot be empty.")
    if not cleaned.endswith("USDT"):
        raise ValidationError(
            f"Invalid symbol '{cleaned}'. Symbol must end with 'USDT' "
            f"(e.g. BTCUSDT, ETHUSDT)."
        )
    return cleaned


def validate_side(side: str) -> str:
    """
    Validate order side.

    Args:
        side: Raw side string (e.g. ``"buy"``).

    Returns:
        Upper-cased side matching ``OrderSide`` enum.

    Raises:
        ValidationError: If side is not BUY or SELL.
    """
    cleaned = side.strip().upper()
    valid_sides = {member.value for member in OrderSide}
    if cleaned not in valid_sides:
        raise ValidationError(
            f"Invalid side '{cleaned}'. Must be one of: {', '.join(sorted(valid_sides))}."
        )
    return cleaned


def validate_order_type(order_type: str) -> str:
    """
    Validate order type.

    Args:
        order_type: Raw order-type string (e.g. ``"limit"``).

    Returns:
        Upper-cased type matching ``OrderType`` enum values.  For user input
        ``"STOP_LIMIT"`` this returns ``"STOP"`` (Binance Futures convention).

    Raises:
        ValidationError: If the order type is not supported.
    """
    cleaned = order_type.strip().upper()

    # Accept "STOP_LIMIT" as an alias for the enum value "STOP".
    alias_map: dict[str, str] = {
        "MARKET": OrderType.MARKET.value,
        "LIMIT": OrderType.LIMIT.value,
        "STOP_LIMIT": OrderType.STOP_LIMIT.value,
        "STOP": OrderType.STOP_LIMIT.value,
    }

    if cleaned not in alias_map:
        raise ValidationError(
            f"Invalid order type '{cleaned}'. "
            f"Must be one of: {', '.join(sorted(alias_map.keys()))}."
        )
    return alias_map[cleaned]


def validate_quantity(quantity: str) -> float:
    """
    Validate order quantity.

    Args:
        quantity: Raw quantity string (e.g. ``"0.001"``).

    Returns:
        Positive float quantity.

    Raises:
        ValidationError: If quantity is not a positive number.
    """
    try:
        value = float(quantity)
    except (ValueError, TypeError) as exc:
        raise ValidationError(
            f"Invalid quantity '{quantity}'. Must be a valid number."
        ) from exc

    if value <= 0:
        raise ValidationError(
            f"Quantity must be positive, got {value}."
        )
    return value


def validate_price(price: str | None, order_type: str) -> float | None:
    """
    Validate order price (required for LIMIT and STOP orders).

    Args:
        price:      Raw price string, or ``None`` if not provided.
        order_type: Already-validated order type value.

    Returns:
        Positive float price, or ``None`` for MARKET orders.

    Raises:
        ValidationError: If price is missing for LIMIT/STOP, or is not a
            positive number.
    """
    requires_price = order_type in (OrderType.LIMIT.value, OrderType.STOP_LIMIT.value)

    if price is None:
        if requires_price:
            raise ValidationError(
                f"Price is required for {order_type} orders."
            )
        return None

    try:
        value = float(price)
    except (ValueError, TypeError) as exc:
        raise ValidationError(
            f"Invalid price '{price}'. Must be a valid number."
        ) from exc

    if value <= 0:
        raise ValidationError(f"Price must be positive, got {value}.")
    return value


def validate_stop_price(
    stop_price: str | None,
    order_type: str,
) -> float | None:
    """
    Validate stop-trigger price (required only for STOP orders).

    Args:
        stop_price: Raw stop-price string, or ``None``.
        order_type: Already-validated order type value.

    Returns:
        Positive float stop price, or ``None`` if not applicable.

    Raises:
        ValidationError: If stop price is missing for STOP orders, or is not
            a positive number.
    """
    is_stop_order = order_type == OrderType.STOP_LIMIT.value

    if stop_price is None:
        if is_stop_order:
            raise ValidationError(
                "Stop price (--stop-price) is required for STOP_LIMIT orders."
            )
        return None

    try:
        value = float(stop_price)
    except (ValueError, TypeError) as exc:
        raise ValidationError(
            f"Invalid stop price '{stop_price}'. Must be a valid number."
        ) from exc

    if value <= 0:
        raise ValidationError(f"Stop price must be positive, got {value}.")
    return value
