"""
Сквозной пользовательский сценарий создания заказа и проверки каталога/корзины (п. 03 ТЗ).
Полный путь TC-M22:
1. Вход -> 2. Поиск -> 3. Карточка -> 4. Корзина -> 5. Оформление -> 6. Заказ.
"""

from __future__ import annotations

import allure
import pytest
from playwright.sync_api import Page

from autotest.steps.common_steps import authenticate_and_prepare_clean_cart
from core.dto import load_test_data
from core.reporting import attach_safe_parameters
from ui.pages.cart_checkout_page import CartPage, CheckoutPage
from ui.pages.catalog_page import CatalogPage, ProductCardPage

DATA = load_test_data()


@allure.epic("UI-автотесты интернет-магазина «АльтаСтрой»")
class TestEndToEndOrder:
    """Сквозной сценарий оформления заказа и сопутствующие сценарии каталога и корзины."""

    @allure.feature("Сквозной сценарий создания заказа (E2E)")
    @allure.story("Полный путь покупателя: Вход → Поиск → Карточка → Корзина → Оформление → Заказ")
    @pytest.mark.e2e
    @pytest.mark.positive
    def test_full_order_creation_e2e(self, page: Page) -> None:
        """Выполняет полный сквозной сценарий TC-M22 от входа в аккаунт до подтверждения номера и суммы заказа."""
        scenario = DATA.e2e_order
        allure.dynamic.title(f"{scenario.case_id} — {scenario.title}")
        allure.dynamic.testcase(scenario.case_id, name=scenario.case_id)
        attach_safe_parameters(
            {
                "ID кейса": scenario.case_id,
                "Поисковый запрос": scenario.search_query,
                "Товар": f"{scenario.product_title} (SKU {scenario.sku})",
                "Количество и вариант": f"{scenario.quantity} {scenario.unit_label}",
                "Ожидаемая цена за ед.": f"{scenario.unit_price} ₽",
                "Ожидаемая итоговая сумма": f"{scenario.expected_items_total} ₽",
                "Получение и оплата": f"{scenario.delivery_label} / {scenario.payment_label}",
            }
        )

        # 1. Вход: успешная авторизация пользователя и гарантия чистой корзины
        login_page = authenticate_and_prepare_clean_cart(page, start_path=DATA.catalog.path)

        # 2. Поиск: ввод запроса и проверка соответствия результатов исходному кейсу
        login_page.header.search_product(scenario.search_query)
        catalog_page = CatalogPage(page)
        catalog_page.verify_search_results_and_open_product(scenario)

        # 3. Карточка: проверка данных, цены и добавление нужного количества в корзину
        product_page = ProductCardPage(page)
        product_page.verify_and_add_to_cart(scenario)

        # 4. Корзина: проверка товара, варианта, количества, цены и итоговой суммы
        cart_page = CartPage(page)
        cart_page.verify_cart_contents(scenario)
        cart_page.proceed_to_checkout()

        # 5. Оформление: обязательные данные, способ получения, оплата, согласие и отправка формы
        checkout_page = CheckoutPage(page)
        captured_order = checkout_page.register_order_stand_interceptor(scenario)
        checkout_page.fill_and_submit_order(scenario)

        # 6. Заказ: подтверждение создания, номер заказа, верный состав, итоговая сумма и пустая корзина
        checkout_page.verify_order_confirmation(scenario, captured_order)

    @allure.feature("Каталог и карточка товара")
    @allure.story("Навигация по разделу «Линолеум» и проверка реквизитов карточки")
    @pytest.mark.positive
    def test_catalog_linoleum_and_product_card(self, page: Page) -> None:
        """Проверяет открытие раздела «Линолеум» и карточки товара из первого отчёта (TC-M01)."""
        cat = DATA.catalog
        allure.dynamic.title(f"{cat.case_id} — раздел «{cat.category_title}» и карточка товара ({cat.sku})")
        allure.dynamic.testcase(cat.case_id, name=cat.case_id)
        attach_safe_parameters(
            {
                "ID кейса": cat.case_id,
                "Раздел": cat.category_title,
                "Товар": cat.product_title,
                "Код товара": cat.sku,
            }
        )

        catalog_page = CatalogPage(page)
        catalog_page.open_category(cat)
        catalog_page.open_product_from_category(cat)

        product_page = ProductCardPage(page)
        product_page.verify_catalog_product_card(cat)

    @allure.feature("Корзина покупателя")
    @allure.story("Удаление последнего товара и контроль пустой корзины в изолированной сессии")
    @pytest.mark.positive
    def test_cart_isolation_and_remove_last_item(self, page: Page) -> None:
        """Проверяет пустую корзину новой сессии, добавление товара и возврат к 0 ₽ после удаления (TC-M17)."""
        case_id = "TC-M17"
        scenario = DATA.e2e_order
        allure.dynamic.title(f"{case_id} — изоляция пустой корзины и удаление последнего товара")
        allure.dynamic.testcase(case_id, name=case_id)
        attach_safe_parameters(
            {
                "ID кейса": case_id,
                "Товар для проверки удаления": f"{scenario.product_title} ({scenario.sku})",
            }
        )

        cart_page = CartPage(page)
        cart_page.open(DATA.catalog.path)
        cart_page.verify_empty_cart()

        product_page = ProductCardPage(page)
        product_page.open(scenario.product_path)
        product_page.add_single_item_to_cart()

        cart_page.remove_item_and_verify_empty()
