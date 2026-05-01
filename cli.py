"""
CLI entry point for the Binance Futures Testnet trading bot.

Parses command-line arguments, validates them, prints an order summary,
places the order via the bot layer, and prints the result.

Usage examples:
    python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001
    python cli.py --symbol ETHUSDT --side SELL --type LIMIT --quantity 0.5 --price 2500
    python cli.py --symbol BTCUSDT --side BUY --type STOP_LIMIT --quantity 0.001 \\
                  --price 70000 --stop-price 69500
"""

from __future__ import annotations

import argparse
import logging
import sys

from bot.client import APIError, AuthenticationError, BinanceFuturesClient, NetworkError
from bot.logging_config import setup_logging
from bot.orders import OrderManager, OrderRequest, OrderResponse
from bot.validators import (
    ValidationError,
    validate_order_type,
    validate_price,
    validate_quantity,
    validate_side,
    validate_stop_price,
    validate_symbol,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    """
    Construct the argparse parser with all supported arguments.

    Returns:
        Configured ``ArgumentParser`` instance.
    """
    parser = argparse.ArgumentParser(
        prog="trading_bot",
        description="Binance Futures Testnet — Simplified Trading Bot",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python cli.py --test\n"
            "  python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001\n"
            "  python cli.py --symbol ETHUSDT --side SELL --type LIMIT --quantity 0.5 --price 2500\n"
        ),
    )
    parser.add_argument("--test", action="store_true", help="Test API connectivity and credentials, then exit")
    parser.add_argument("--symbol", default=None, help="Trading pair (e.g. BTCUSDT)")
    parser.add_argument("--side", default=None, help="BUY or SELL")
    parser.add_argument("--type", default=None, dest="order_type", help="MARKET, LIMIT, or STOP_LIMIT")
    parser.add_argument("--quantity", default=None, help="Order quantity (e.g. 0.001)")
    parser.add_argument("--price", default=None, help="Limit price (required for LIMIT / STOP_LIMIT)")
    parser.add_argument("--stop-price", default=None, help="Trigger price (required for STOP_LIMIT)")
    return parser


# ---------------------------------------------------------------------------
# Display helpers
# ---------------------------------------------------------------------------


def print_order_summary(request: OrderRequest) -> None:
    """
    Print a human-friendly order summary before placement.

    Args:
        request: The validated order request.
    """
    print("\n=== ORDER SUMMARY ===")
    print(f"Symbol   : {request.symbol}")
    print(f"Side     : {request.side}")
    print(f"Type     : {request.order_type}")
    print(f"Quantity : {request.quantity}")
    if request.price is not None:
        print(f"Price    : {request.price:.2f}")
    if request.stop_price is not None:
        print(f"Stop     : {request.stop_price:.2f}")
    print("---------------------")
    print("Placing order...")


def print_order_result(response: OrderResponse) -> None:
    """
    Print a human-friendly order result after placement.

    Args:
        response: The parsed order response from Binance.
    """
    print("\n=== ORDER RESULT ===")
    print(f"Order ID     : {response.order_id}")
    print(f"Status       : {response.status}")
    print(f"Executed Qty : {response.executed_qty}")
    print(f"Avg Price    : {response.avg_price}")
    print("---------------------")
    print("Order placed successfully!")


# ---------------------------------------------------------------------------
# Connection test
# ---------------------------------------------------------------------------


def run_connection_test() -> None:
    """
    Verify server connectivity and API key validity, then exit.

    Prints clear pass/fail status for each check so the user can isolate
    whether the issue is network, key, or permission related.
    """
    print("\n=== CONNECTION TEST ===")

    try:
        client = BinanceFuturesClient()
    except EnvironmentError as exc:
        print(f" Config : {exc}")
        sys.exit(1)

    # Step 1 — server reachable?
    try:
        client.test_connectivity()
        print(" Server : Binance Futures Testnet is reachable")
    except NetworkError as exc:
        print(f" Server : {exc}")
        sys.exit(1)

    # Step 2 — API key + signature valid?
    try:
        account = client.test_api_key()
        balance_count = len(account.get("assets", []))
        print(f" Auth   : API key is valid ({balance_count} assets found)")
    except AuthenticationError as exc:
        print(f" Auth   : {exc.message}")
        print("\n  Troubleshooting:")
        print("  1. Make sure your keys are from https://testnet.binancefuture.com")
        print("     (NOT the spot testnet at testnet.binance.vision)")
        print("  2. Try generating a fresh API key pair on the futures testnet")
        print("  3. Verify the .env file has no extra spaces or quotes")
        sys.exit(1)
    except APIError as exc:
        print(f" Auth   : API error {exc.code}: {exc.message}")
        sys.exit(1)

    print("---------------------")
    print("All checks passed — you are ready to trade!\n")


# ---------------------------------------------------------------------------
# Main flow
# ---------------------------------------------------------------------------


def main() -> None:
    """
    Application entry point.

    1. Parse CLI arguments.
    2. If ``--test``, run connectivity check and exit.
    3. Validate all inputs.
    4. Print order summary.
    5. Place the order.
    6. Print the result (or a clear error message).
    """
    setup_logging()
    parser = build_parser()
    args = parser.parse_args()

    # --- Test mode ---------------------------------------------------------
    if args.test:
        run_connection_test()
        return

    # --- Require order arguments when not in test mode ---------------------
    missing = [f for f in ("symbol", "side", "order_type", "quantity")
               if getattr(args, f) is None]
    if missing:
        parser.error(
            f"the following arguments are required: "
            f"{', '.join('--' + f.replace('_', '-') for f in missing)}"
        )

    # --- Validate inputs ---------------------------------------------------
    try:
        symbol = validate_symbol(args.symbol)
        side = validate_side(args.side)
        order_type = validate_order_type(args.order_type)
        quantity = validate_quantity(args.quantity)
        price = validate_price(args.price, order_type)
        stop_price = validate_stop_price(args.stop_price, order_type)
    except ValidationError as exc:
        print(f"\n Validation error: {exc}", file=sys.stderr)
        sys.exit(1)

    request = OrderRequest(
        symbol=symbol,
        side=side,
        order_type=order_type,
        quantity=quantity,
        price=price,
        stop_price=stop_price,
    )

    print_order_summary(request)

    # --- Place order -------------------------------------------------------
    try:
        client = BinanceFuturesClient()
        manager = OrderManager(client)
        response = manager.place_order(request)
    except EnvironmentError as exc:
        print(f"\n Configuration error: {exc}", file=sys.stderr)
        logger.error("Configuration error: %s", exc)
        sys.exit(1)
    except AuthenticationError as exc:
        print(f"\n Authentication failed: {exc.message}", file=sys.stderr)
        logger.error("Authentication error: %s", exc)
        sys.exit(1)
    except APIError as exc:
        print(f"\n API error ({exc.code}): {exc.message}", file=sys.stderr)
        logger.error("API error: %s", exc)
        sys.exit(1)
    except NetworkError as exc:
        print(f"\n Network error: {exc}", file=sys.stderr)
        logger.error("Network error: %s", exc)
        sys.exit(1)

    print_order_result(response)
    logger.info("Order %d placed successfully.", response.order_id)


if __name__ == "__main__":
    main()
