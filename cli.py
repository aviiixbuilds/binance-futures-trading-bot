"""CLI for placing MARKET and LIMIT orders on the Binance Futures testnet.

Examples:
    python cli.py place-order --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01
    python cli.py place-order -s BTCUSDT --side SELL -t LIMIT -q 0.01 -p 105000
    python cli.py check-connection
"""

from __future__ import annotations

import logging
from decimal import Decimal, InvalidOperation
from typing import Annotated

import typer
from pydantic import ValidationError as PydanticValidationError
from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from bot.client import BinanceFuturesClient
from bot.config import Settings, get_settings
from bot.exceptions import TradingBotError
from bot.logging_config import configure_logging, get_logger
from bot.orders import OrderResult, OrderService
from bot.validators import OrderRequest, OrderSide, OrderType

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Place MARKET and LIMIT orders on the Binance USDT-M Futures testnet.",
)
console = Console()
error_console = Console(stderr=True)


@app.command("place-order")
def place_order(
    symbol: Annotated[str, typer.Option("--symbol", "-s", help="Trading pair, e.g. BTCUSDT.")],
    side: Annotated[
        OrderSide, typer.Option("--side", help="Order direction.", case_sensitive=False)
    ],
    order_type: Annotated[
        OrderType, typer.Option("--type", "-t", help="Order type.", case_sensitive=False)
    ],
    quantity: Annotated[
        str, typer.Option("--quantity", "-q", help="Order size in the base asset.")
    ],
    price: Annotated[
        str | None, typer.Option("--price", "-p", help="Limit price (required for LIMIT).")
    ] = None,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Skip the confirmation prompt.")] = False,
) -> None:
    """Validate, confirm and submit an order to the futures testnet."""
    request = _build_request(symbol, side, order_type, quantity, price)
    _render_summary(request)

    if not yes and not typer.confirm("Submit this order?", default=False):
        console.print("[yellow]Aborted - no order was placed.[/yellow]")
        raise typer.Exit(code=1)

    _, logger, client, service = _bootstrap()
    console.print(f"Submitting to Binance Futures [bold]{client.mode}[/bold]...")
    try:
        result = service.place_order(request)
    except TradingBotError as exc:
        logger.exception("order placement failed")
        _render_error(exc)
        raise typer.Exit(code=1) from exc
    _render_result(result)


@app.command("check-connection")
def check_connection() -> None:
    """Verify the API credentials can reach the testnet."""
    _, logger, client, _ = _bootstrap()
    console.print(f"Connecting to Binance Futures [bold]{client.mode}[/bold]...")
    try:
        client.ping()
    except TradingBotError as exc:
        logger.exception("connection check failed")
        _render_error(exc)
        raise typer.Exit(code=1) from exc
    console.print("[green]Connected.[/green] Your API credentials are valid.")


def _bootstrap() -> tuple[Settings, logging.Logger, BinanceFuturesClient, OrderService]:
    try:
        settings = get_settings()
    except TradingBotError as exc:
        _render_error(exc)
        raise typer.Exit(code=1) from exc
    configure_logging(settings.log_dir, settings.log_level)
    logger = get_logger()
    client = BinanceFuturesClient(settings, get_logger("client"))
    service = OrderService(client, get_logger("orders"))
    return settings, logger, client, service


def _build_request(
    symbol: str, side: OrderSide, order_type: OrderType, quantity: str, price: str | None
) -> OrderRequest:
    errors: list[str] = []
    qty = _safe_decimal("quantity", quantity, errors)
    prc = _safe_decimal("price", price, errors) if price is not None else None
    if errors or qty is None:
        _render_validation_messages(errors)
        raise typer.Exit(code=1)
    try:
        return OrderRequest(
            symbol=symbol, side=side, order_type=order_type, quantity=qty, price=prc
        )
    except PydanticValidationError as exc:
        _render_validation_messages(_format_errors(exc))
        raise typer.Exit(code=1) from exc


def _safe_decimal(field: str, raw: str | None, errors: list[str]) -> Decimal | None:
    try:
        value = Decimal(str(raw))
    except (InvalidOperation, ValueError):
        errors.append(f"{field}: '{raw}' is not a valid number.")
        return None
    if not value.is_finite():
        errors.append(f"{field}: '{raw}' is not a valid number.")
        return None
    return value


def _format_errors(exc: PydanticValidationError) -> list[str]:
    messages = []
    for error in exc.errors():
        message = error["msg"].removeprefix("Value error, ")
        location = ".".join(str(part) for part in error["loc"])
        messages.append(f"{location}: {message}" if location else message)
    return messages


def _fmt(value: Decimal) -> str:
    """Format a Decimal for display without trailing zeros or sci-notation."""
    return format(value.normalize(), "f")


def _render_summary(request: OrderRequest) -> None:
    table = Table(show_header=False, box=box.SIMPLE, pad_edge=False)
    table.add_column("Field", style="bold cyan")
    table.add_column("Value")
    table.add_row("Symbol", request.symbol)
    table.add_row("Side", request.side.value)
    table.add_row("Type", request.order_type.value)
    table.add_row("Quantity", _fmt(request.quantity))
    if request.price is not None:
        table.add_row("Price", _fmt(request.price))
    console.print(Panel(table, title="Order request", border_style="cyan", expand=False))


def _render_result(result: OrderResult) -> None:
    styles = {"FILLED": "green", "NEW": "yellow", "PARTIALLY_FILLED": "yellow"}
    style = styles.get(result.status, "magenta")
    table = Table(show_header=False, box=box.SIMPLE, pad_edge=False)
    table.add_column("Field", style="bold")
    table.add_column("Value")
    table.add_row("Order ID", str(result.order_id))
    table.add_row("Symbol", result.symbol)
    table.add_row("Side", result.side)
    table.add_row("Status", f"[{style}]{result.status}[/{style}]")
    table.add_row("Executed qty", _fmt(result.executed_qty))
    table.add_row("Avg price", _fmt(result.avg_price) if result.avg_price else "-")
    console.print(Panel(table, title="Order accepted", border_style="green", expand=False))
    console.print(
        f"[bold green]Success:[/bold green] order {result.order_id} is now {result.status}."
    )


def _render_validation_messages(messages: list[str]) -> None:
    body = "\n".join(f"  - {m}" for m in messages)
    error_console.print(Panel(body, title="Invalid input", border_style="red", expand=False))


def _render_error(exc: Exception) -> None:
    error_console.print(Panel(str(exc), title=type(exc).__name__, border_style="red", expand=False))


if __name__ == "__main__":
    app()
