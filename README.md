# Binance Futures Testnet — Simplified Trading Bot

A production-grade CLI trading bot for placing MARKET, LIMIT, and STOP-LIMIT
orders on the Binance USDT-M Futures Testnet.  Built with clean layered
architecture, full type hints, and Pydantic v2 models.

---

## Prerequisites

| Requirement | Version |
|---|---|
| Python | 3.10+ |
| pip | latest |
| Binance Futures Testnet account | [Register here](https://testnet.binancefuture.com) |

---

## Setup

```bash

cd trading_bot

# Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate        

# Install dependencies
pip install -r requirements.txt

# Configure API credentials in .env file
BINANCE_API_KEY="your_api_key_here"
BINANCE_API_SECRE="your_secret_key_here"
```

---

## Usage

### Market BUY

```bash
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001
```

### Limit SELL

```bash
python cli.py --symbol ETHUSDT --side SELL --type LIMIT --quantity 0.5 --price 2500
```

### Stop-Limit BUY (Bonus)

> **Note:** Binance requires a minimum notional of $100 (quantity x price >= 100).
> For a BUY stop, the trigger price must be **above** the current market price.

```bash
python cli.py --symbol BTCUSDT --side BUY --type STOP_LIMIT --quantity 0.002 \
              --price 120000 --stop-price 115000
```

### Test API Connectivity

```bash
python cli.py --test
```

---

## Sample Output

```
=== ORDER SUMMARY ===
Symbol   : BTCUSDT
Side     : BUY
Type     : MARKET
Quantity : 0.001
---------------------
Placing order...

=== ORDER RESULT ===
Order ID     : 13096397234
Status       : NEW
Executed Qty : 0.0000
Avg Price    : 0.00
---------------------
Order placed successfully!
```

On failure the bot prints a clear error, for example:

```
Validation error: Price is required for LIMIT orders.
```

---

## Project Structure

```
trading_bot/
├── bot/
│   ├── __init__.py          # Package docstring
│   ├── client.py            # HTTP transport: signing, sending, exceptions
│   ├── orders.py            # Business logic: dispatcher, Pydantic models
│   ├── validators.py        # Input validation (symbol, side, qty, price)
│   └── logging_config.py    # Rotating file + console logging setup
├── cli.py                   # CLI entry point (argparse)
├── config.py                # Enums, constants, .env loading
├── .env.example             # API key template
├── .gitignore
├── requirements.txt
└── README.md
```

---

## Logging

| Handler | Level | Purpose |
|---|---|---|
| Console (`stderr`) | `INFO` | Clean user-facing summaries |
| File (`logs/trading_bot.log`) | `DEBUG` | Full request / response details |

Log format: `[TIMESTAMP] [LEVEL] [MODULE] — message`

The log file rotates at **5 MB** with **3 backups**.

API secrets and signatures are never written to logs.

---

