"""
Базовая обёртка над элементами страницы (BaseElement) согласно п. 04–06 ТЗ.
Поддерживает CSS-селекторы и XPath, явные условия состояния Playwright,
настраиваемые тайм-ауты, подробную диагностику при превышении тайм-аута и маскирование секретов.
"""

from __future__ import annotations

import allure
from playwright.sync_api import Locator, Page, TimeoutError as PlaywrightTimeoutError, expect

from core.config import settings
from core.logger import MASK_PLACEHOLDER, logger, mask_sensitive_text


class BaseElement:
    """Обёртка над локатором Playwright с логированием шагов, ожиданиями состояния и диагностикой ошибок."""

    def __init__(self, page: Page, selector: str, name: str, timeout_ms: int | None = None) -> None:
        self.page = page
        self.selector = selector
        self.name = name
        self.timeout_ms = timeout_ms or settings.default_timeout_ms

    @property
    def locator(self) -> Locator:
        """Возвращает нативный Locator Playwright (автоматически распознаёт CSS или XPath)."""
        return self.page.locator(self.selector)

    def _highlight_for_demo(self, step_caption: str) -> None:
        """В видимом режиме (HEADLESS=false) подсвечивает целевой элемент рамкой и обновляет плашку текущего шага."""
        if settings.headless or self.page.is_closed():
            return
        safe_caption = mask_sensitive_text(step_caption)
        try:
            self.locator.first.evaluate(
                """(el, caption) => {
                    el.scrollIntoView({ block: 'center', inline: 'nearest', behavior: 'instant' });
                    const prevOutline = el.style.outline;
                    const prevOffset = el.style.outlineOffset;
                    el.style.outline = '3px solid #2563eb';
                    el.style.outlineOffset = '2px';
                    setTimeout(() => {
                        el.style.outline = prevOutline;
                        el.style.outlineOffset = prevOffset;
                    }, 1800);
                    if (typeof window.__agyShowStep === 'function') {
                        window.__agyShowStep(caption);
                    }
                }""",
                safe_caption,
            )
        except Exception:  # noqa: BLE001
            pass

    def _raise_diagnostic_timeout(self, action: str, timeout: int, cause: Exception) -> None:
        """Формирует информативную диагностику при превышении тайм-аута и логирует место сбоя (п. 05–06 ТЗ)."""
        current_url = mask_sensitive_text(self.page.url) if not self.page.is_closed() else "<страница закрыта>"
        diagnostic_msg = (
            f"[ДИАГНОСТИКА ТАЙМ-АУТА] Превышено время ожидания ({timeout} мс) при выполнении '{action}'. "
            f"Элемент: '{self.name}' | Локатор: '{self.selector}' | URL страницы: '{current_url}'."
        )
        logger.error(diagnostic_msg)
        allure.attach(
            f"{diagnostic_msg}\nИсходное исключение: {mask_sensitive_text(str(cause))}",
            name=f"Диагностика тайм-аута: {self.name}",
            attachment_type=allure.attachment_type.TEXT,
        )
        raise AssertionError(diagnostic_msg) from cause

    def wait_for_state(
        self,
        state: str = "visible",
        timeout_ms: int | None = None,
    ) -> BaseElement:
        """
        Ожидает перехода элемента в заданное состояние ('visible', 'attached', 'hidden', 'detached')
        без фиксированных задержек (п. 05 ТЗ).
        """
        effective_timeout = timeout_ms or self.timeout_ms
        logger.debug(
            "Ожидание состояния '%s' для элемента '%s' (%s), тайм-аут=%s мс",
            state,
            self.name,
            self.selector,
            effective_timeout,
        )
        try:
            self.locator.first.wait_for(state=state, timeout=effective_timeout)  # type: ignore[arg-type]
        except PlaywrightTimeoutError as exc:
            self._raise_diagnostic_timeout(f"ожидание состояния '{state}'", effective_timeout, exc)
        return self

    def wait_for_visible(self, timeout_ms: int | None = None) -> BaseElement:
        """Явное ожидание видимости элемента на странице."""
        return self.wait_for_state(state="visible", timeout_ms=timeout_ms)

    def wait_for_hidden(self, timeout_ms: int | None = None) -> BaseElement:
        """Явное ожидание скрытия/исчезновения элемента."""
        return self.wait_for_state(state="hidden", timeout_ms=timeout_ms)

    def click(self, timeout_ms: int | None = None) -> None:
        """Кликает по элементу после ожидания его видимости и доступности."""
        effective_timeout = timeout_ms or self.timeout_ms
        with allure.step(f"Клик по элементу «{self.name}»"):
            logger.info("Шаг UI: клик по элементу '%s' (локатор: %s)", self.name, self.selector)
            try:
                self.wait_for_visible(timeout_ms=effective_timeout)
                self._highlight_for_demo(f"Клик: {self.name}")
                self.locator.first.click(timeout=effective_timeout)
            except PlaywrightTimeoutError as exc:
                self._raise_diagnostic_timeout("клик по элементу", effective_timeout, exc)

    def fill(self, value: str, *, is_secret: bool = False, timeout_ms: int | None = None) -> None:
        """
        Очищает поле и вводит значение.
        При is_secret=True маскирует вводимое значение в логах и шагах Allure (п. 06 Защита данных).
        """
        effective_timeout = timeout_ms or self.timeout_ms
        display_value = MASK_PLACEHOLDER if is_secret else mask_sensitive_text(value)
        if not value:
            display_value = "<пустая строка>"

        with allure.step(f"Ввод значения «{display_value}» в поле «{self.name}»"):
            logger.info(
                "Шаг UI: ввод значения '%s' в поле '%s' (локатор: %s)",
                display_value,
                self.name,
                self.selector,
            )
            try:
                self.wait_for_visible(timeout_ms=effective_timeout)
                self._highlight_for_demo(f"Ввод «{display_value}» → {self.name}")
                self.locator.first.fill(value, timeout=effective_timeout)
            except PlaywrightTimeoutError as exc:
                self._raise_diagnostic_timeout("ввод текста в поле", effective_timeout, exc)

    def fill_masked_phone(self, digits_10: str, timeout_ms: int | None = None) -> None:
        """
        Заполняет поле телефона с маской jquery.maskedinput '+7 (999) 999-99-99',
        маскируя контактные данные в логах и Allure (п. 06 ТЗ).
        """
        effective_timeout = timeout_ms or self.timeout_ms
        expected_formatted = f"+7 ({digits_10[:3]}) {digits_10[3:6]}-{digits_10[6:8]}-{digits_10[8:10]}"
        with allure.step(f"Ввод телефона «+7***MASKED***» в поле «{self.name}»"):
            logger.info("Шаг UI: ввод маскированного телефона в поле '%s' (локатор: %s)", self.name, self.selector)
            try:
                self.wait_for_visible(timeout_ms=effective_timeout)
                self._highlight_for_demo(f"Ввод телефона (+7***MASKED***) → {self.name}")
                self.locator.first.evaluate(
                    """(el, formatted) => {
                        el.value = formatted;
                        if (window.jQuery) {
                            window.jQuery(el).val(formatted).trigger('input').trigger('change').trigger('blur');
                        } else {
                            el.dispatchEvent(new Event('input', { bubbles: true }));
                            el.dispatchEvent(new Event('change', { bubbles: true }));
                        }
                    }""",
                    expected_formatted,
                )
                expect(self.locator.first).to_have_value(expected_formatted, timeout=effective_timeout)
            except (PlaywrightTimeoutError, AssertionError) as exc:
                self._raise_diagnostic_timeout("ввод телефона по маске", effective_timeout, exc)

    def get_text(self, timeout_ms: int | None = None) -> str:
        """Возвращает текстовое содержимое элемента после ожидания его видимости."""
        effective_timeout = timeout_ms or self.timeout_ms
        try:
            self.wait_for_visible(timeout_ms=effective_timeout)
            text = (self.locator.first.inner_text(timeout=effective_timeout) or "").strip()
            logger.debug("Получен текст элемента '%s': '%s'", self.name, mask_sensitive_text(text))
            return text
        except PlaywrightTimeoutError as exc:
            self._raise_diagnostic_timeout("чтение текста элемента", effective_timeout, exc)
            return ""

    def get_input_value(self, timeout_ms: int | None = None) -> str:
        """Возвращает текущее значение value поля ввода."""
        effective_timeout = timeout_ms or self.timeout_ms
        try:
            self.wait_for_state(state="attached", timeout_ms=effective_timeout)
            return self.locator.first.input_value(timeout=effective_timeout)
        except PlaywrightTimeoutError as exc:
            self._raise_diagnostic_timeout("чтение значения поля ввода", effective_timeout, exc)
            return ""

    def get_attribute(self, attr_name: str, timeout_ms: int | None = None) -> str | None:
        """Возвращает значение атрибута элемента."""
        effective_timeout = timeout_ms or self.timeout_ms
        try:
            self.wait_for_state(state="attached", timeout_ms=effective_timeout)
            return self.locator.first.get_attribute(attr_name, timeout=effective_timeout)
        except PlaywrightTimeoutError as exc:
            self._raise_diagnostic_timeout(f"чтение атрибута '{attr_name}'", effective_timeout, exc)
            return None

    def is_visible(self) -> bool:
        """Проверяет, виден ли элемент в текущий момент."""
        return self.locator.first.is_visible()

    def is_checked(self, timeout_ms: int | None = None) -> bool:
        """Проверяет состояние чекбокса или радиокнопки."""
        effective_timeout = timeout_ms or self.timeout_ms
        try:
            self.wait_for_state(state="attached", timeout_ms=effective_timeout)
            return self.locator.first.is_checked(timeout=effective_timeout)
        except PlaywrightTimeoutError as exc:
            self._raise_diagnostic_timeout("проверка состояния checked", effective_timeout, exc)
            return False

    def count(self) -> int:
        """Возвращает количество найденных в DOM элементов по локатору."""
        return self.locator.count()

    def should_contain_text(self, expected_substring: str, timeout_ms: int | None = None) -> None:
        """Проверяет, что элемент содержит ожидаемый текст (с механизмом авто-ожидания Playwright expect)."""
        effective_timeout = timeout_ms or self.timeout_ms
        with allure.step(f"Проверка текста элемента «{self.name}»: ожидается «{expected_substring}»"):
            logger.info(
                "Проверка UI: элемент '%s' должен содержать текст '%s'",
                self.name,
                expected_substring,
            )
            try:
                expect(self.locator.first).to_contain_text(expected_substring, timeout=effective_timeout)
                self._highlight_for_demo(f"Проверено: {self.name} содержит «{expected_substring}»")
            except (PlaywrightTimeoutError, AssertionError) as exc:
                self._raise_diagnostic_timeout(
                    f"проверка наличия текста '{expected_substring}'",
                    effective_timeout,
                    exc,
                )

    def should_have_value(self, expected_value: str, timeout_ms: int | None = None) -> None:
        """Проверяет значение поля ввода через явное ожидание Playwright expect."""
        effective_timeout = timeout_ms or self.timeout_ms
        safe_expected = mask_sensitive_text(expected_value)
        with allure.step(f"Проверка значения поля «{self.name}»: ожидается «{safe_expected}»"):
            try:
                expect(self.locator.first).to_have_value(expected_value, timeout=effective_timeout)
            except (PlaywrightTimeoutError, AssertionError) as exc:
                self._raise_diagnostic_timeout(
                    f"проверка значения поля '{safe_expected}'",
                    effective_timeout,
                    exc,
                )
