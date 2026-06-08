"""Binance Futures API client (wraps python-binance)."""

from __future__ import annotations

import logging
from typing import Any

from binance.client import Client
from binance.exceptions import BinanceAPIException, BinanceRequestException
from requests.exceptions import ConnectionError as RequestsConnectionError
from requests.exceptions import Timeout as RequestsTimeout

from .config import Settings
from .exceptions import APIRequestError, AuthenticationError, ExchangeError, NetworkError
from .logging_config import get_logger

# Binance error codes that mean the API key/secret was rejected.
_AUTH_ERROR_CODES = {-1022, -2014, -2015}
_SENSITIVE_KEYS = {"signature", "apikey", "api_key", "secret", "api_secret", "timestamp"}


def _redact(payload: dict[str, Any]) -> dict[str, Any]:
    return {k: ("***" if k.lower() in _SENSITIVE_KEYS else v) for k, v in payload.items()}


class BinanceFuturesClient:
    """Owns the connection, logs traffic, and maps library errors to ours."""

    def __init__(self, settings: Settings, logger: logging.Logger | None = None) -> None:
        self._settings = settings
        self._log = logger or get_logger("client")
        self._client = Client(
            api_key=settings.api_key,
            api_secret=settings.api_secret,
            testnet=settings.testnet,
            requests_params={"timeout": settings.request_timeout},
        )

    @property
    def mode(self) -> str:
        return "TESTNET" if self._settings.testnet else "LIVE"

    def ping(self) -> None:
        """Check credentials and connectivity with a signed balance call."""
        endpoint = "GET /fapi/v2/balance"
        self._log.info("request  | endpoint=%s | payload=%s", endpoint, "{}")
        try:
            self._client.futures_account_balance(recvWindow=self._settings.recv_window)
        except (BinanceAPIException, BinanceRequestException) as exc:
            raise self._translate(endpoint, exc) from exc
        except (RequestsConnectionError, RequestsTimeout) as exc:
            raise self._network_error(endpoint, exc) from exc
        self._log.info("response | endpoint=%s | status=OK", endpoint)

    def create_order(self, params: dict[str, Any]) -> dict[str, Any]:
        """Submit a futures order and return the raw exchange response."""
        endpoint = "POST /fapi/v1/order"
        # RESULT (not the default ACK) so MARKET orders report their fill status.
        payload = {
            **params,
            "recvWindow": self._settings.recv_window,
            "newOrderRespType": "RESULT",
        }
        self._log.info("request  | endpoint=%s | payload=%s", endpoint, _redact(payload))
        try:
            response: dict[str, Any] = self._client.futures_create_order(**payload)
        except (BinanceAPIException, BinanceRequestException) as exc:
            raise self._translate(endpoint, exc) from exc
        except (RequestsConnectionError, RequestsTimeout) as exc:
            raise self._network_error(endpoint, exc) from exc
        self._log.info(
            "response | endpoint=%s | status=%s | payload=%s",
            endpoint,
            response.get("status"),
            response,
        )
        return response

    def get_order(self, symbol: str, order_id: int) -> dict[str, Any]:
        """Fetch the current state of a previously placed order."""
        endpoint = "GET /fapi/v1/order"
        payload = {"symbol": symbol, "orderId": order_id, "recvWindow": self._settings.recv_window}
        self._log.info("request  | endpoint=%s | payload=%s", endpoint, _redact(payload))
        try:
            response: dict[str, Any] = self._client.futures_get_order(**payload)
        except (BinanceAPIException, BinanceRequestException) as exc:
            raise self._translate(endpoint, exc) from exc
        except (RequestsConnectionError, RequestsTimeout) as exc:
            raise self._network_error(endpoint, exc) from exc
        self._log.info(
            "response | endpoint=%s | status=%s | payload=%s",
            endpoint,
            response.get("status"),
            response,
        )
        return response

    def _translate(self, endpoint: str, exc: Exception) -> ExchangeError:
        if isinstance(exc, BinanceAPIException):
            self._log.error(
                "api error | endpoint=%s | http=%s | code=%s | message=%s",
                endpoint,
                exc.status_code,
                exc.code,
                exc.message,
            )
            if exc.code in _AUTH_ERROR_CODES:
                return AuthenticationError(
                    "Binance rejected your API credentials. Check BINANCE_API_KEY / "
                    "BINANCE_API_SECRET and that the keys are enabled for the Futures testnet."
                )
            return APIRequestError(
                f"Binance rejected the request: {exc.message} (code {exc.code})."
            )
        self._log.error("request error | endpoint=%s | error=%s", endpoint, exc)
        return APIRequestError(f"Could not build a valid request for Binance: {exc}")

    def _network_error(self, endpoint: str, exc: Exception) -> NetworkError:
        self._log.error("network error | endpoint=%s | error=%s", endpoint, exc)
        return NetworkError("Could not reach Binance. Check your connection and try again.")
