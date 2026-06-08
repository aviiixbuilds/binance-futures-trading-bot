# Binance Futures Testnet Trading Bot

A command-line trading bot for placing **MARKET** and **LIMIT** orders on the
[Binance USDT-M Futures testnet](https://testnet.binancefuture.com). It is
built as a small, cleanly layered application with strict input validation,
structured logging, and friendly terminal output.

> ⚠️ **Testnet only by default.** The bot points at the Binance Futures
> *testnet* out of the box. No real funds are ever at risk unless you
> deliberately set `BINANCE_TESTNET=false`.

---

## Table of contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Project structure](#project-structure)
- [Getting your Binance testnet keys](#getting-your-binance-testnet-keys)
- [Environment variables](#environment-variables)
- [Installation](#installation)
- [Usage](#usage)
- [Example output](#example-output)
- [Logging](#logging)
- [Error handling](#error-handling)
- [Assumptions](#assumptions)
- [Future improvements](#future-improvements)

---

## Overview

The bot lets you submit futures orders from the terminal:

- **Order types:** `MARKET`, `LIMIT`
- **Sides:** `BUY`, `SELL`
- **Inputs:** symbol, side, order type, quantity, and price (for `LIMIT`)
- **Output:** a formatted request summary, the exchange `orderId`, `status`,
  `executedQty`, `avgPrice` (when available), and a clear success/failure message

It is intentionally focused: it does one thing (place orders) well, with the
structure and safety you would expect from production code.

---

## Architecture

The code follows a strict **separation of concerns** across three layers, so
each part is easy to read, test, and change independently.

```
            ┌─────────────────────────────────────────┐
            │                cli.py                     │  Presentation
            │  Typer + Rich: parse args, confirm,       │  (terminal I/O)
            │  render summaries, colours, errors        │
            └───────────────────┬─────────────────────┘
                                │ OrderRequest (validated)
            ┌───────────────────▼─────────────────────┐
            │             bot/orders.py                 │  Business logic
            │  Build exchange params, interpret the     │  (domain rules)
            │  response into a tidy OrderResult         │
            └───────────────────┬─────────────────────┘
                                │ params dict / raw response
            ┌───────────────────▼─────────────────────┐
            │             bot/client.py                 │  Transport
            │  Wraps python-binance, logs traffic,      │  (API access)
            │  translates errors to our exceptions      │
            └───────────────────────────────────────────┘

  Cross-cutting: bot/config.py (settings) · bot/validators.py (input models)
                 bot/logging_config.py (logging) · bot/exceptions.py (errors)
```

**Why it is structured this way**

- **`client.py`** is the only module that imports `python-binance`. If the
  exchange SDK ever changes, the blast radius is one file.
- **`orders.py`** holds domain logic (which params a LIMIT order needs, how to
  read `avgPrice`) and has no knowledge of HTTP or the CLI.
- **`cli.py`** only deals with input/output. It validates early, so bad input
  is rejected instantly without needing valid API keys.
- **`validators.py`** centralises every validation rule in a Pydantic model,
  making the rules declarative and unit-testable.
- Custom **exceptions** let the CLI catch one base type (`TradingBotError`) and
  present a clean message instead of a raw traceback.

---

## Project structure

```
.
├── bot/
│   ├── __init__.py
│   ├── client.py          # Transport layer (python-binance wrapper)
│   ├── orders.py          # Business logic (build/interpret orders)
│   ├── validators.py      # Pydantic input models + rules
│   ├── logging_config.py  # Rotating-file logging setup
│   ├── exceptions.py      # Custom exception hierarchy
│   └── config.py          # Settings loaded from .env
├── logs/                  # Rotating logs are written here at runtime
├── sample_logs/           # Example log output (success + error cases)
├── cli.py                 # CLI entry point
├── .env.example           # Template for your credentials
├── requirements.txt
└── README.md
```

---

## Getting your Binance testnet keys

1. Go to **https://testnet.binancefuture.com** and log in (you can sign in with
   a GitHub or Google account — it is separate from your real Binance account).
2. Scroll to the bottom of the trading screen and open the **API Key** tab.
3. Click **Generate** (or "Create API Key") to create a key/secret pair.
4. Copy the **API Key** and **Secret Key**. The secret is shown only once.
5. The testnet seeds your account with mock USDT, so you can trade immediately.

These keys work **only** on the testnet and cannot touch real funds.

---

## Environment variables

Configuration is read from a `.env` file (see [`.env.example`](.env.example)).

| Variable                  | Required | Default | Description                                       |
| ------------------------- | -------- | ------- | ------------------------------------------------- |
| `BINANCE_API_KEY`         | ✅       | —       | Your Futures testnet API key.                     |
| `BINANCE_API_SECRET`      | ✅       | —       | Your Futures testnet API secret.                  |
| `BINANCE_TESTNET`         | ❌       | `true`  | `true` → testnet, `false` → live exchange.        |
| `BINANCE_RECV_WINDOW`     | ❌       | `5000`  | Validity window (ms) for signed requests.         |
| `REQUEST_TIMEOUT_SECONDS` | ❌       | `10`    | HTTP timeout for API calls.                       |
| `LOG_DIR`                 | ❌       | `logs`  | Directory for log files.                          |
| `LOG_LEVEL`               | ❌       | `INFO`  | `DEBUG` / `INFO` / `WARNING` / `ERROR`.           |

Secrets are **never** logged or printed.

---

## Installation

Requires **Python 3.11+**.

```bash
# 1. Clone the repository
git clone <your-repo-url>
cd <repo>

# 2. Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure your credentials
cp .env.example .env
#   then edit .env and paste in your testnet API key + secret

# 5. (optional) Verify connectivity
python cli.py check-connection
```

---

## Usage

```bash
# General help
python cli.py --help
python cli.py place-order --help

# MARKET buy
python cli.py place-order \
    --symbol BTCUSDT \
    --side BUY \
    --type MARKET \
    --quantity 0.01

# LIMIT sell (price required)
python cli.py place-order \
    --symbol BTCUSDT \
    --side SELL \
    --type LIMIT \
    --quantity 0.01 \
    --price 105000

# Short flags + skip the confirmation prompt
python cli.py place-order -s ETHUSDT --side BUY -t MARKET -q 0.5 --yes

# Check that your credentials work
python cli.py check-connection
```

Before any order is sent, the bot prints a summary and asks for confirmation
(unless you pass `--yes`).

---

## Example output

**Successful MARKET order**

```
╭──────── Order request ────────╮
│  Symbol     BTCUSDT            │
│  Side       BUY                │
│  Type       MARKET            │
│  Quantity   0.01              │
╰───────────────────────────────╯
Submit this order? [y/N]: y
Submitting to Binance Futures TESTNET...
╭───────── Order accepted ──────╮
│  Order ID       3956012345    │
│  Symbol         BTCUSDT       │
│  Side           BUY           │
│  Status         FILLED        │
│  Executed qty   0.010         │
│  Avg price      60950.20      │
╰───────────────────────────────╯
Success: order 3956012345 is now FILLED.
```

**Validation error (LIMIT without a price)**

```
╭──────────── Invalid input ─────────────╮
│   - price is required for LIMIT orders. │
╰─────────────────────────────────────────╯
```

**Authentication failure**

```
╭───────────── AuthenticationError ───────────────╮
│  Binance rejected your API credentials. Check   │
│  BINANCE_API_KEY / BINANCE_API_SECRET and make  │
│  sure the keys are enabled for the Futures       │
│  testnet.                                        │
╰─────────────────────────────────────────────────╯
```

See [`sample_logs/`](sample_logs/) for the matching log records.

---

## Logging

Logging is configured once in [`bot/logging_config.py`](bot/logging_config.py)
and uses **rotating files** so logs never grow without bound.

- **`logs/trading_bot.log`** — every request, response and lifecycle event at
  the configured level.
- **`logs/errors.log`** — errors only, for fast triage.
- **Rotation:** 5 MB per file, 5 backups kept.

Each record captures the **timestamp**, **level**, **component**, and a
structured message containing the **endpoint**, **request payload**,
**response payload / status**, and any **exception**:

```
2026-06-05 14:32:10 | INFO     | trading_bot.client | request  | endpoint=POST /fapi/v1/order | payload={'symbol': 'BTCUSDT', 'side': 'BUY', 'type': 'MARKET', 'quantity': '0.01', 'recvWindow': 5000}
2026-06-05 14:32:11 | INFO     | trading_bot.client | response | endpoint=POST /fapi/v1/order | status=FILLED | payload={...}
```

> 🔒 **Secrets are redacted.** API keys, secrets and signatures are masked
> before any payload reaches a log handler.

---

## Error handling

Every failure mode maps to a specific, user-friendly outcome:

| Situation                       | Exception             | What the user sees                          |
| ------------------------------- | --------------------- | ------------------------------------------- |
| Bad CLI input / failed rules    | `OrderValidationError`| A red "Invalid input" panel listing each issue |
| Missing/invalid `.env`          | `ConfigurationError`  | A prompt to copy `.env.example` and add keys |
| Wrong API key / permissions     | `AuthenticationError` | Guidance to check the credentials            |
| Bad params, filters, precision  | `APIRequestError`     | The exchange's reason and error code         |
| Connection / timeout            | `NetworkError`        | A "could not reach Binance" message          |

All of these derive from a single `TradingBotError` base, and the process exits
with a non-zero status code so the bot is safe to use in scripts.

---

## Assumptions

- The bot targets the **USDT-M Futures** testnet (not Spot or COIN-M).
- `LIMIT` orders use **Good-Til-Cancelled (GTC)** time-in-force, which is the
  most common default.
- Quantity/price **precision** and symbol-specific filters are enforced by
  Binance; the bot surfaces the exchange's rejection rather than duplicating
  every per-symbol rule locally.
- Credentials are supplied via environment variables / `.env`; nothing is
  hardcoded.
- One order per invocation keeps the CLI predictable and scriptable.

---

## Future improvements

- Additional order types (`STOP_MARKET`, `TAKE_PROFIT`, trailing stops).
- A pre-flight check against `exchangeInfo` to validate tick/lot size locally
  and give instant feedback before hitting the API.
- Order management commands (`cancel-order`, `get-order`, `open-orders`).
- Reduce-only / leverage / position-side controls.
- A `--dry-run` flag that validates and logs without submitting.
- Structured (JSON) logs for ingestion by log aggregators.
- A small retry/back-off policy for transient network errors.
```
