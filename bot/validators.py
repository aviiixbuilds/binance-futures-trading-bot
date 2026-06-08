"""Order request validation."""

from __future__ import annotations

import re
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_SYMBOL_PATTERN = re.compile(r"^[A-Z0-9]{5,20}$")


class OrderSide(StrEnum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(StrEnum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"


class OrderRequest(BaseModel):
    """A validated, normalised order request."""

    model_config = ConfigDict(frozen=True)

    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: Decimal = Field(..., gt=0)
    price: Decimal | None = Field(default=None, gt=0)

    @field_validator("symbol", mode="before")
    @classmethod
    def _normalise_symbol(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("symbol must be text, e.g. BTCUSDT.")
        symbol = value.strip().upper()
        if not _SYMBOL_PATTERN.match(symbol):
            raise ValueError(f"'{value}' is not a valid symbol. Expected a pair like BTCUSDT.")
        return symbol

    @model_validator(mode="after")
    def _check_price_rules(self) -> OrderRequest:
        if self.order_type is OrderType.LIMIT and self.price is None:
            raise ValueError("price is required for LIMIT orders.")
        if self.order_type is OrderType.MARKET and self.price is not None:
            raise ValueError("price must not be provided for MARKET orders.")
        return self
