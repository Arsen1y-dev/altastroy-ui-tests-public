"""Базовый класс Page Object (BasePage) с методами навигации и ожидания состояния страницы (п. 04–05 ТЗ)."""

from __future__ import annotations

import re

import allure
from playwright.sync_api import Page, TimeoutError as PlaywrightTimeoutError, expect

from core.config import settings
from core.logger import logger, mask_sensitive_text
from ui.components.header_component import HeaderComponent


class BasePage:
    """Базовый Page Object для всех страниц тестируемого веб-приложения."""

    def __init__(self, page: Page) -> None:
        self.page = page
        self.base_url = settings.base_url
        self.header = HeaderComponent(page)

    def open(self, relative_path: str = "", *, wait_until: str = "domcontentloaded") -> BasePage:
        """Открывает страницу по относительному пути от BASE_URL и ждёт готовности DOM и локальных скриптов."""
        path = relative_path.lstrip("/")
        target_url = f"{self.base_url}/{path}" if path else self.base_url
        with allure.step(f"Открытие страницы: {target_url}"):
            logger.info("Навигация на страницу: %s (wait_until=%s)", target_url, wait_until)
            try:
                self.page.goto(target_url, wait_until=wait_until, timeout=settings.navigation_timeout_ms)  # type: ignore[arg-type]
                self.page.wait_for_function(
                    "() => Boolean(window.jQuery && window.jQuery.isReady && window.jQuery.fn && window.jQuery.fn.mask)",
                    timeout=settings.default_timeout_ms,
                )
            except PlaywrightTimeoutError as exc:
                msg = (
                    f"[ДИАГНОСТИКА НАВИГАЦИИ] Превышен тайм-аут ({settings.navigation_timeout_ms} мс) "
                    f"при загрузке '{target_url}'."
                )
                logger.error(msg)
                raise AssertionError(msg) from exc
        return self

    def verify_url_contains(self, expected_part: str) -> None:
        """Проверяет, что текущий URL страницы содержит ожидаемую подстроку (явное ожидание Playwright)."""
        with allure.step(f"Проверка перехода на URL, содержащий «{expected_part}»"):
            logger.info(
                "Ожидание URL, содержащего '%s' (текущий URL: %s)",
                expected_part,
                mask_sensitive_text(self.page.url),
            )
            try:
                expect(self.page).to_have_url(
                    re.compile(rf".*{re.escape(expected_part)}.*"),
                    timeout=settings.navigation_timeout_ms,
                )
            except (PlaywrightTimeoutError, AssertionError) as exc:
                msg = (
                    f"[ДИАГНОСТИКА НАВИГАЦИИ] Ожидался переход на URL с '{expected_part}', "
                    f"фактический URL: '{mask_sensitive_text(self.page.url)}'"
                )
                logger.error(msg)
                raise AssertionError(msg) from exc

    def visual_demo_pause(self, caption: str = "", *, multiplier: float = 1.0) -> None:
        """
        Визуальная пауза только для режима живой демонстрации (HEADLESS=false, DEMO_PAUSE_MS > 0),
        чтобы проверяющий успел увидеть итоговое состояние экрана (не используется для синхронизации).
        """
        if settings.headless or settings.demo_pause_ms <= 0 or self.page.is_closed():
            return
        if caption:
            safe_caption = mask_sensitive_text(caption)
            try:
                self.page.evaluate(
                    "(text) => { if (typeof window.__agyShowStep === 'function') window.__agyShowStep(text); }",
                    safe_caption,
                )
            except Exception:  # noqa: BLE001
                pass
        self.page.wait_for_timeout(int(settings.demo_pause_ms * multiplier))
