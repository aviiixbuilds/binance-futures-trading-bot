"""Order business logic: build orders and interpret the exchange response."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from .client import BinanceFuturesClient
from .exceptions import APIRequestError, ExchangeError
from .logging_config import get_logger
from .validators import OrderRequest, OrderType


@dataclass(frozen=True)
class OrderResult:
    """Normalised view of an exchange order response."""

    order_id: int
    symbol: str
    side: str
    order_type: str
    status: str
    requested_qty: Decimal
    executed_qty: Decimal
    avg_price: Decimal | None

    @property
    def is_filled(self) -> bool:
        return self.status == "FILLED"


class OrderService:
    """Turns a validated OrderRequest into an order on the exchange."""

    def __init__(self, client: BinanceFuturesClient, logger: logging.Logger | None = None) -> None:
        self._client = client
        self._log = logger or get_logger("orders")

    def place_order(self, request: OrderRequest) -> OrderResult:
        """Place a validated order and return the parsed result.

        A filled order's create response omits avgPrice, so we re-query those to
        report the fill price. Resting orders are reported straight from the ack.
        """
        params = self._build_params(request)
        self._log.info(
            "placing %s %s order | symbol=%s qty=%s",
            request.order_type.value,
            request.side.value,
            request.symbol,
            request.quantity,
        )
        response = self._client.create_order(params)
        if Decimal(str(response.get("executedQty", "0"))) > 0:
            try:
                response = self._client.get_order(request.symbol, int(response["orderId"]))
            except ExchangeError:
                pass  # order is placed; fall back to the create response
        result = self._parse_response(request, response)
        self._log.info(
            "order placed | id=%s status=%s executedQty=%s avgPrice=%s",
            result.order_id,
            result.status,
            result.executed_qty,
            result.avg_price if result.avg_price is not None else "-",
        )
        return result

    @staticmethod
    def _build_params(request: OrderRequest) -> dict[str, Any]:
        params: dict[str, Any] = {
            "symbol": request.symbol,
            "side": request.side.value,
            "type": request.order_type.value,
            "quantity": format(request.quantity, "f"),  # avoid scientific notation
        }
        if request.order_type is OrderType.LIMIT:
            params["price"] = format(request.price, "f")
            params["timeInForce"] = "GTC"
        return params

    @staticmethod
    def _parse_response(request: OrderRequest, response: dict[str, Any]) -> OrderResult:
        try:
            return OrderResult(
                order_id=int(response["orderId"]),
                symbol=response.get("symbol", request.symbol),
                side=response.get("side", request.side.value),
                order_type=response.get("type", request.order_type.value),
                status=response.get("status", "UNKNOWN"),
                requested_qty=request.quantity,
                executed_qty=Decimal(str(response.get("executedQty", "0"))),
                avg_price=_avg_price(response.get("avgPrice")),
            )
        except (KeyError, ValueError, TypeError, InvalidOperation) as exc:
            raise APIRequestError(f"Unexpected order response from Binance: {response}") from exc


def _avg_price(raw: object) -> Decimal | None:
    """Average fill price, or None when the order is not filled yet."""
    if raw is None or raw == "":
        return None
    price = Decimal(str(raw))
    return price if price > 0 else None
