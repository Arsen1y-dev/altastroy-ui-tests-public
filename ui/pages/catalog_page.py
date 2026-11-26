"""Page Objects каталога, результатов поиска и карточки товара (п. 03 и п. 04 ТЗ)."""

from __future__ import annotations

import re

import allure
from playwright.sync_api import Page, expect

from core.config import settings
from core.dto import CatalogScenarioDTO, OrderScenarioDTO
from core.logger import logger
from ui.elements.base_element import BaseElement
from ui.pages.base_page import BasePage


def parse_rub_amount(raw_text: str) -> int:
    """Извлекает целую сумму в рублях из строки вида '2 177 ₽' или '6 531 Р'."""
    digits = re.sub(r"\D", "", raw_text or "")
    if not digits:
        raise AssertionError(f"Не удалось извлечь числовую стоимость из строки: '{raw_text}'")
    return int(digits)


class CatalogPage(BasePage):
    """Работа со страницами разделов каталога и результатами поиска."""

    def __init__(self, page: Page) -> None:
        super().__init__(page)
        self.heading = BaseElement(page, "h1.page-title", "Заголовок раздела каталога")
        self.section_search = BaseElement(page, "#filter_search", "Фильтр-поиск по разделу")
        self.result_items = BaseElement(page, ".item", "Карточки товаров в выдаче")

    def open_category(self, data: CatalogScenarioDTO) -> None:
        with allure.step(f"Открыть раздел каталога «{data.category_title}» и проверить заголовок и фильтр"):
            self.open(data.path)
            self.heading.should_contain_text(data.category_title)
            self.section_search.wait_for_visible()

    def open_product_from_category(self, data: CatalogScenarioDTO) -> None:
        with allure.step(f"Открыть из каталога карточку товара «{data.product_title}»"):
            product_link = self.page.locator(".item__name").filter(
                has_text=re.compile(rf"^{re.escape(data.product_title)}$")
            )
            expect(product_link).to_have_attribute(
                "href",
                re.compile(re.escape(data.product_path) + r"(\?.*)?$"),
                timeout=settings.default_timeout_ms,
            )
            with self.page.expect_navigation(wait_until="domcontentloaded", timeout=settings.navigation_timeout_ms):
                product_link.first.click()
            self.page.wait_for_function(
                "() => Boolean(window.jQuery && window.jQuery.isReady && window.jQuery.fn && window.jQuery.fn.mask)",
                timeout=settings.default_timeout_ms,
            )
            self.verify_url_contains(data.product_path)

    def verify_search_results_and_open_product(self, scenario: OrderScenarioDTO) -> None:
        """
        Этап 2 сквозного сценария (Поиск):
        проверяет URL выдачи, наличие результатов и соответствие найденной карточки запросу и кейсу.
        """
        with allure.step(
            f"Этап 2 (Поиск): проверить выдачу по запросу «{scenario.search_query}» и открыть карточку товара"
        ):
            self.verify_url_contains("format=search")
            self.result_items.wait_for_visible()
            total_found = self.result_items.count()
            assert total_found > 0, f"По поисковому запросу '{scenario.search_query}' не найдено ни одного товара."

            matching_card = self.page.locator(".item").filter(has_text=scenario.product_title).first
            expect(matching_card).to_be_visible(timeout=settings.default_timeout_ms)
            expect(matching_card).to_contain_text("₽", timeout=settings.default_timeout_ms)

            product_link = matching_card.locator(".item__name")
            expect(product_link).to_have_attribute(
                "href",
                re.compile(re.escape(scenario.product_path) + r"(\?.*)?$"),
                timeout=settings.default_timeout_ms,
            )
            logger.info(
                "Поиск вернул %s поз.; найден целевой товар '%s', переход в карточку.",
                total_found,
                scenario.product_title,
            )
            with self.page.expect_navigation(wait_until="domcontentloaded", timeout=settings.navigation_timeout_ms):
                product_link.click()
            self.page.wait_for_function(
                "() => Boolean(window.jQuery && window.jQuery.isReady && window.jQuery.fn && window.jQuery.fn.mask)",
                timeout=settings.default_timeout_ms,
            )
            self.verify_url_contains(scenario.product_path)


class ProductCardPage(BasePage):
    """Page Object карточки товара: проверка данных, цены и добавление выбранного количества в корзину."""

    def __init__(self, page: Page) -> None:
        super().__init__(page)
        self.heading = BaseElement(page, "h1.page-title", "Название товара в карточке")
        self.sku = BaseElement(page, ".detail-asaid__id span", "Код товара (SKU)")
        self.price = BaseElement(page, ".detail-asaid-price__val", "Цена товара в карточке")
        self.params = BaseElement(page, ".detail-params", "Характеристики товара")
        self.unit_option = BaseElement(page, ".detail-asaid-calc__option", "Единица измерения (вариант)")
        self.qty_input = BaseElement(page, ".detail-asaid .js-number-input", "Поле количества товара")
        self.qty_plus = BaseElement(page, ".detail-asaid .js-number-plus", "Кнопка увеличения количества «+»")
        self.add_to_cart_btn = BaseElement(page, ".detail-asaid .add-to-cart", "Кнопка «Добавить в корзину»")

    def verify_catalog_product_card(self, data: CatalogScenarioDTO) -> None:
        with allure.step(f"Проверить название, код товара и отображение цены в карточке «{data.product_title}»"):
            expect(self.heading.locator).to_have_text(data.product_title, timeout=settings.default_timeout_ms)
            expect(self.sku.locator).to_have_text(data.sku, timeout=settings.default_timeout_ms)
            self.price.should_contain_text("₽")

    def verify_and_add_to_cart(self, scenario: OrderScenarioDTO) -> int:
        """
        Проверяет название, артикул, бренд, вариант измерения, цену и доступность кнопки «Добавить в корзину»,
        затем выставляет нужное количество и добавляет товар в корзину.
        """
        with allure.step(
            f"Этап 3 (Карточка): проверить данные и цену товара и добавить {scenario.quantity} {scenario.unit_label} в корзину"
        ):
            expect(self.heading.locator).to_have_text(scenario.product_title, timeout=settings.default_timeout_ms)
            expect(self.sku.locator).to_have_text(scenario.sku, timeout=settings.default_timeout_ms)
            self.params.should_contain_text(scenario.expected_brand)
            self.unit_option.should_contain_text(scenario.unit_label)

            price_text = self.price.get_text()
            actual_unit_price = parse_rub_amount(price_text)
            assert actual_unit_price == scenario.unit_price, (
                f"Цена в карточке товара ({actual_unit_price} ₽) не совпадает с ожидаемой ({scenario.unit_price} ₽)."
            )

            self.add_to_cart_btn.wait_for_visible()
            expect(self.add_to_cart_btn.locator).to_be_enabled(timeout=settings.default_timeout_ms)

            for _ in range(scenario.quantity - 1):
                self.qty_plus.click()
            self.qty_input.should_have_value(str(scenario.quantity))

            self.add_to_cart_btn.click()
            try:
                expect(self.header.cart_counter.locator).to_have_text(str(scenario.quantity), timeout=3000)
            except AssertionError:
                logger.debug("Повторный клик по «Добавить в корзину» после завершения привязки content.js.")
                self.add_to_cart_btn.click()
            self.header.wait_for_cart_counter(scenario.quantity)
            logger.info(
                "Товар '%s' (SKU=%s) в количестве %s шт. добавлен в корзину по цене %s ₽.",
                scenario.product_title,
                scenario.sku,
                scenario.quantity,
                actual_unit_price,
            )
            return actual_unit_price

    @allure.step("Добавить 1 единицу товара в корзину из карточки")
    def add_single_item_to_cart(self) -> None:
        """Добавляет 1 шт. товара в корзину с ожиданием привязки обработчика content.js и обновления счётчика."""
        self.add_to_cart_btn.wait_for_visible()
        self.add_to_cart_btn.click()
        try:
            expect(self.header.cart_counter.locator).to_have_text("1", timeout=3000)
        except AssertionError:
            logger.debug("Повторный клик по «Добавить в корзину» после привязки обработчика content.js.")
            self.add_to_cart_btn.click()
        self.header.wait_for_cart_counter(1)
