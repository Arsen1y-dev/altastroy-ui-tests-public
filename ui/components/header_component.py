"""Компонент верхней панели сайта «АльтаСтрой»: профиль, поиск и корзина (п. 04 ТЗ)."""

from __future__ import annotations

import allure
from playwright.sync_api import Page, TimeoutError as PlaywrightTimeoutError, expect

from core.config import settings
from core.logger import logger
from ui.elements.base_element import BaseElement


class HeaderComponent:
    """Общий UI-компонент шапки магазина, доступный на всех страницах."""

    def __init__(self, page: Page) -> None:
        self.page = page
        self.guest_profile = BaseElement(page, ".header-bar .js-sign-in-btn", "Кнопка входа (профиль гостя)")
        self.account = BaseElement(page, '.header-bar a[href="/account/"]', "Ссылка в личный кабинет покупателя")
        self.cart = BaseElement(page, '.header-bar a[href="/cart/"]', "Ссылка в корзину")
        self.cart_counter = BaseElement(page, "#cart__counter", "Счётчик товаров в корзине")
        self.search_input = BaseElement(page, "#searchField", "Поле поиска по каталогу")
        self.search_submit = BaseElement(page, "#searchSubmit", "Кнопка запуска поиска")

    @allure.step("Выполнить поиск товара через шапку сайта по запросу «{query}»")
    def search_product(self, query: str) -> None:
        """Вводит поисковый запрос в шапке и ожидает загрузки страницы результатов поиска."""
        self.search_input.fill(query)
        with self.page.expect_navigation(wait_until="domcontentloaded", timeout=settings.navigation_timeout_ms):
            self.search_submit.click()

    @allure.step("Дождаться обновления счётчика корзины в шапке до значения «{expected_count}»")
    def wait_for_cart_counter(self, expected_count: int) -> None:
        """Явно ожидает изменения счётчика корзины без фиксированных задержек (п. 05 ТЗ)."""
        logger.info("Ожидание значения счётчика корзины #cart__counter = %s", expected_count)
        try:
            expect(self.cart_counter.locator).to_have_text(
                str(expected_count),
                timeout=settings.default_timeout_ms,
            )
        except (PlaywrightTimeoutError, AssertionError) as exc:
            actual = self.cart_counter.locator.inner_text() if self.cart_counter.count() else "<не найден>"
            msg = (
                f"[ДИАГНОСТИКА КОРЗИНЫ] Счётчик корзины не принял ожидаемое значение '{expected_count}'. "
                f"Фактическое значение: '{actual}'."
            )
            logger.error(msg)
            raise AssertionError(msg) from exc
