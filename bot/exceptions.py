"""Custom exceptions for the trading bot."""


class TradingBotError(Exception):
    """Base class for all errors raised by the bot."""


class ConfigurationError(TradingBotError):
    """Configuration is missing or invalid."""


class OrderValidationError(TradingBotError):
    """An order request failed validation."""


class ExchangeError(TradingBotError):
    """Base class for exchange and network failures."""


class AuthenticationError(ExchangeError):
    """Binance rejected the API credentials."""


class APIRequestError(ExchangeError):
    """Binance rejected the request (bad params, filters, etc.)."""


class NetworkError(ExchangeError):
    """The exchange could not be reached."""
