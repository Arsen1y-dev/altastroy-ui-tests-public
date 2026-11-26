"""Интеграция с Allure Report: безопасные параметры, диагностика, скриншот при падении или причина недоступности (п. 06 ТЗ)."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit
import allure
from playwright.sync_api import Page
from core.logger import logger, mask_sensitive_text, MASK_PLACEHOLDER

SENSITIVE_KEY_SUBSTRINGS = (
    "password",
    "passwd",
    "pwd",
    "secret",
    "token",
    "cookie",
    "phone",
    "email",
    "identifier",
    "contact",
    "postal",
)


def mask_param_value(key: str, value: Any) -> str:
    """Маскирует значение параметра, если ключ или содержимое относится к чувствительным данным."""
    str_val = str(value) if value is not None else ""
    if not str_val:
        return "<ПУСТО>"

    key_lower = key.lower()
    if any(k in key_lower for k in ("password", "passwd", "pwd", "secret", "token", "cookie")):
        return MASK_PLACEHOLDER

    if any(k in key_lower for k in ("phone", "email", "identifier", "contact", "buyer", "recipient", "логин", "почт", "телефон")):
        masked = mask_sensitive_text(str_val)
        if masked != str_val:
            return masked
        # Маскируем середину идентификатора/контакта, оставляя крайние символы для диагностики класса ошибки
        if len(str_val) <= 3:
            return MASK_PLACEHOLDER
        return f"{str_val[:2]}***{str_val[-1:]}"

    return mask_sensitive_text(str_val)


def attach_safe_parameters(params: dict[str, Any]) -> None:
    """Добавляет в отчёт Allure параметры набора данных с обязательным маскированием секретов и контактов."""
    safe_summary_lines: list[str] = []
    for key, val in params.items():
        safe_val = mask_param_value(key, val)
        allure.dynamic.parameter(key, safe_val)
        safe_summary_lines.append(f"{key}: {safe_val}")

    allure.attach(
        "\n".join(safe_summary_lines),
        name="Безопасные параметры набора данных",
        attachment_type=allure.attachment_type.TEXT,
    )


def attach_screenshot_or_reason(page: Page | None, test_name: str) -> None:
    """
    Прикрепляет скриншот страницы к Allure-отчёту при падении теста.
    Если скриншот недоступен (страница закрыта, не инициализирована или произошла ошибка) —
    прикрепляет текстовое вложение с точной причиной (п. 06 ТЗ).
    """
    if page is None:
        reason = "Скриншот недоступен: объект браузерной страницы (Page) не был инициализирован."
        logger.warning(reason)
        allure.attach(
            reason,
            name="Причина недоступности скриншота",
            attachment_type=allure.attachment_type.TEXT,
        )
        return

    if page.is_closed():
        reason = "Скриншот недоступен: вкладка браузера (Page) уже была закрыта к моменту фиксации падения."
        logger.warning(reason)
        allure.attach(
            reason,
            name="Причина недоступности скриншота",
            attachment_type=allure.attachment_type.TEXT,
        )
        return

    try:
        form_fields = page.locator("input:not([type=hidden]), textarea, [contenteditable=true]")
        masks = [form_fields, page.locator("iframe")]
        if urlsplit(page.url).path.startswith("/account/"):
            masks.append(page.locator(".main"))
        screenshot_bytes = page.screenshot(full_page=True, timeout=5000, mask=masks)
        allure.attach(
            screenshot_bytes,
            name=f"Скриншот при падении [{test_name}]",
            attachment_type=allure.attachment_type.PNG,
        )
        logger.info("Скриншот при падении теста '%s' успешно прикреплён в Allure.", test_name)
    except Exception as exc:  # noqa: BLE001
        reason = mask_sensitive_text(
            f"Скриншот недоступен из-за ошибки при захвате экрана: {type(exc).__name__}: {exc}"
        )
        logger.error(reason)
        allure.attach(
            reason,
            name="Причина недоступности скриншота",
            attachment_type=allure.attachment_type.TEXT,
        )


def attach_failure_diagnostics(page: Page | None, test_name: str, failure_repr: str) -> None:
    """Прикрепляет безопасную диагностику места сбоя (URL, заголовок страницы, стек ошибки без секретов)."""
    lines = [f"Тест: {test_name}"]
    if page is not None and not page.is_closed():
        try:
            lines.append(f"Текущий URL: {mask_sensitive_text(page.url)}")
            lines.append(f"Заголовок страницы: {mask_sensitive_text(page.title())}")
        except Exception as exc:  # noqa: BLE001
            lines.append(f"Не удалось получить метаданные страницы: {mask_sensitive_text(str(exc))}")
    else:
        lines.append("Состояние страницы: недоступна или закрыта")

    lines.append("\n--- Детали сбоя (маскированные) ---")
    lines.append(mask_sensitive_text(failure_repr))

    allure.attach(
        "\n".join(lines),
        name="Диагностика сбоя",
        attachment_type=allure.attachment_type.TEXT,
    )
