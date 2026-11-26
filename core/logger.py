"""Логирование с поддержкой уровней DEBUG, INFO, WARN, ERROR и маскированием секретов (п. 06 ТЗ)."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from core.config import PROJECT_ROOT, settings

MASK_PLACEHOLDER = "***MASKED***"

# Регулярные выражения для маскирования паролей, контактов (email/телефонов), токенов и cookies
SENSITIVE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # Пароли, токены, cookies в формате key=value или "key": "value"
    (
        re.compile(
            r"(?i)(password|passwd|pwd|secret|token|access_token|refresh_token|authorization|cookie|set-cookie|session_id|sessionid|phpsessid)"
            r"(\s*[:=]\s*['\"]?)([^'\"\s,;}{&]+)(['\"]?)"
        ),
        rf"\1\2{MASK_PLACEHOLDER}\4",
    ),
    # Bearer-токены
    (
        re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9\-._~+/]+=*"),
        rf"\1{MASK_PLACEHOLDER}",
    ),
    # Email-адреса (включая URL-кодированные %40)
    (
        re.compile(r"[a-zA-Z0-9_.+-]+(?:@|%40)[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+"),
        "***@***.***",
    ),
    # Телефонные номера (+7 (999) 999-99-99, +7999..., 8 999 ...)
    (
        re.compile(r"(?<!\d)(\+7|8)[\s\-()]{0,3}\d{3}[\s\-()]{0,3}\d{3}[\s\-]{0,2}\d{2}[\s\-]{0,2}\d{2}(?!\d)"),
        "+7***MASKED***",
    ),
]


def mask_sensitive_text(text: str) -> str:
    """Маскирует пароли, контакты, токены, cookies и секреты из конфигурации в произвольной строке."""
    if not text:
        return text

    masked = str(text)
    for secret in settings.secret_values:
        if secret in masked:
            masked = masked.replace(secret, MASK_PLACEHOLDER)

    for pattern, replacement in SENSITIVE_PATTERNS:
        masked = pattern.sub(replacement, masked)

    return masked


class SensitiveDataFilter(logging.Filter):
    """Фильтр логов, исключающий попадание паролей, контактов, токенов и cookies в консоль и файлы."""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.args:
            record.msg = mask_sensitive_text( record.getMessage() )
            record.args = ()
        else:
            record.msg = mask_sensitive_text(str(record.msg))
        return True


def _resolve_log_level(level_name: str) -> int:
    mapping = {
        "DEBUG": logging.DEBUG,
        "INFO": logging.INFO,
        "WARN": logging.WARNING,
        "WARNING": logging.WARNING,
        "ERROR": logging.ERROR,
    }
    return mapping.get(level_name.upper(), logging.INFO)


def get_logger(name: str = "autotest") -> logging.Logger:
    """Создаёт и настраивает логгер с записью в консоль и файл logs/autotest.log."""
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    level = _resolve_log_level(settings.log_level)
    logger.setLevel(level)
    logger.propagate = False

    logs_dir: Path = PROJECT_ROOT / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_file = logs_dir / "autotest.log"

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-5s | [%(name)s] %(filename)s:%(lineno)d - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    sensitive_filter = SensitiveDataFilter()

    console_handler = logging.StreamHandler()
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)
    console_handler.addFilter(sensitive_filter)

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)
    file_handler.addFilter(sensitive_filter)

    logger.addHandler(console_handler)
    logger.addHandler(file_handler)
    return logger


logger = get_logger("autotest")
