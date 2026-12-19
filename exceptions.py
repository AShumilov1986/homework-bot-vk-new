class BotError(Exception):
    """Базовое исключение для ошибок работы бота."""


class MissingTokensError(BotError):
    """Отсутствуют обязательные переменные окружения."""


class APIResponseError(BotError):
    """Ответ API отличается от ожидаемого."""
