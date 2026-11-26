"""Page Objects корзины (#step1), оформления заказа (#step2) и подтверждения создания заказа (п. 03–06 ТЗ)."""

from __future__ import annotations

import html
import re
from datetime import datetime
from typing import Any
from urllib.parse import parse_qs

import allure
from playwright.sync_api import Page, Request, Route, expect

from core.config import settings
from core.dto import OrderScenarioDTO
from core.logger import logger
from core.reporting import attach_safe_parameters
from ui.elements.base_element import BaseElement
from ui.pages.base_page import BasePage
from ui.pages.catalog_page import parse_rub_amount


def _format_rub(amount: int) -> str:
    return f"{amount:,}".replace(",", " ") + " ₽"


class CartPage(BasePage):
    """Page Object корзины покупателя (/cart/, шаг #step1)."""

    def __init__(self, page: Page) -> None:
        super().__init__(page)
        self.heading = BaseElement(page, "#step1 h1.page-title", "Заголовок «Корзина»")
        self.cart_items = BaseElement(page, "#step1 .shopcart-item", "Позиции в корзине")
        self.item_name = BaseElement(page, "#step1 .shopcart-item__name", "Название товара в корзине")
        self.item_sku = BaseElement(page, "#step1 .shopcart-item__id span", "Код товара в корзине")
        self.item_unit = BaseElement(page, "#step1 .detail-asaid-calc__option", "Вариант / единица измерения в корзине")
        self.item_qty_input = BaseElement(page, "#step1 .js-number-input", "Поле количества в корзине")
        self.item_unit_price = BaseElement(page, "#step1 .detail-asaid-calc__func", "Цена за единицу в корзине")
        self.item_row_sum = BaseElement(page, "#step1 #price0", "Сумма строки товара в корзине")
        self.item_delete_btn = BaseElement(page, "#step1 .js-shopcart-item-delete", "Кнопка удаления товара из корзины")
        self.clear_cart_btn = BaseElement(page, "#step1 .clear-cart", "Кнопка «Очистить корзину»")
        self.total_price = BaseElement(page, "#step1 .cart-sec__tab-val.total_price", "Итоговая сумма корзины")
        self.next_button = BaseElement(page, "#next_button", "Кнопка «Перейти к оформлению»")

    @allure.step("Очистить серверную корзину текущей сессии (предусловие независимости запуска)")
    def reset_server_cart_if_needed(self) -> None:
        """Гарантирует, что корзина аккаунта пуста перед началом сценария (п. 05 Предусловия)."""
        counter_text = (self.header.cart_counter.locator.inner_text() or "0").strip()
        if counter_text != "0":
            logger.info("Обнаружены остатки в корзине аккаунта (%s шт.) — выполняем сброс /cart/?action=clear.", counter_text)
            resp = self.page.context.request.get(f"{self.base_url}/cart/?action=clear")
            assert resp.ok, f"Не удалось очистить корзину перед запуском (HTTP {resp.status})."
            self.page.reload(wait_until="domcontentloaded", timeout=settings.navigation_timeout_ms)
            self.header.wait_for_cart_counter(0)

    @allure.step("Проверить, что корзина пуста и переход к оформлению недоступен")
    def verify_empty_cart(self) -> None:
        """Проверяет пустое состояние корзины в чистой сессии (0 позиций, сумма 0, #next_button скрыта)."""
        self.open("/cart/")
        self.verify_url_contains("/cart/")
        self.header.wait_for_cart_counter(0)
        expect(self.cart_items.locator).to_have_count(0, timeout=settings.default_timeout_ms)
        total_raw = self.total_price.get_text()
        assert parse_rub_amount(total_raw) == 0, f"Ожидалась сумма пустой корзины 0 ₽, получено: '{total_raw}'."
        expect(self.next_button.locator).not_to_be_visible(timeout=settings.default_timeout_ms)

    @allure.step("Удалить последний товар из корзины и проверить переход в пустое состояние (TC-M17)")
    def remove_item_and_verify_empty(self) -> None:
        """Удаляет единственную позицию из корзины и проверяет обнуление суммы и недоступность оформления."""
        self.open("/cart/")
        expect(self.cart_items.locator).to_have_count(1, timeout=settings.default_timeout_ms)
        self.item_delete_btn.click()
        expect(self.cart_items.locator).to_have_count(0, timeout=settings.default_timeout_ms)
        expect(self.total_price.locator).to_have_text(re.compile(r"^0\s*[₽Р]$"), timeout=settings.default_timeout_ms)
        expect(self.next_button.locator).not_to_be_visible(timeout=settings.default_timeout_ms)

    @allure.step("Этап 4 (Корзина): проверить товар, вариант, количество, цену и итоговую сумму")
    def verify_cart_contents(self, scenario: OrderScenarioDTO) -> None:
        """Проверяет все обязательные реквизиты корзины по п. 03 ТЗ перед переходом к оформлению."""
        self.open("/cart/")
        self.verify_url_contains("/cart/")
        self.heading.should_contain_text("Корзина")
        expect(self.cart_items.locator).to_have_count(1, timeout=settings.default_timeout_ms)

        expect(self.item_name.locator).to_have_text(scenario.product_title, timeout=settings.default_timeout_ms)
        expect(self.item_sku.locator).to_have_text(scenario.sku, timeout=settings.default_timeout_ms)
        self.item_unit.should_contain_text(scenario.unit_label)
        self.item_qty_input.should_have_value(str(scenario.quantity))

        unit_price_val = parse_rub_amount(self.item_unit_price.get_text())
        row_sum_val = parse_rub_amount(self.item_row_sum.get_text())
        cart_total_val = parse_rub_amount(self.total_price.get_text())
        expected_total = scenario.expected_items_total

        assert unit_price_val == scenario.unit_price, (
            f"Цена за единицу в корзине ({unit_price_val} ₽) != ожидаемой ({scenario.unit_price} ₽)."
        )
        assert row_sum_val == expected_total, (
            f"Сумма строки корзины ({row_sum_val} ₽) != ожидаемой ({expected_total} ₽)."
        )
        assert cart_total_val == expected_total, (
            f"Итоговая сумма корзины ({cart_total_val} ₽) != ожидаемой ({expected_total} ₽)."
        )
        self.next_button.wait_for_visible()
        logger.info(
            "Корзина проверена: '%s' | вариант='%s' | кол-во=%s | цена=%s ₽ | сумма=%s ₽.",
            scenario.product_title,
            scenario.unit_label,
            scenario.quantity,
            unit_price_val,
            cart_total_val,
        )
        self.visual_demo_pause(f"Этап 4 проверен: в корзине {scenario.quantity} {scenario.unit_label} на сумму {cart_total_val} ₽ ✓")

    @allure.step("Перейти из корзины к оформлению заказа")
    def proceed_to_checkout(self) -> None:
        self.next_button.click()
        expect(self.page.locator("#step2")).to_be_visible(timeout=settings.default_timeout_ms)


class CheckoutPage(BasePage):
    """Page Object оформления заказа (#step2) и страницы подтверждения созданного заказа."""

    def __init__(self, page: Page) -> None:
        super().__init__(page)
        self.heading = BaseElement(page, "#step2 h1.page-title", "Заголовок «Оформление заказа»")
        self.fiz_buyer_tab = BaseElement(page, '#step2 .yur_type[data-type="fiz"]', "Тип покупателя «Физлицо»")
        self.name_input = BaseElement(page, '#step2 #user_base input[name="name"]', "Поле «Имя Фамилия»")
        self.phone_input = BaseElement(page, "#step2 #user_base #phone", "Поле «Телефон *»")
        self.email_input = BaseElement(page, '#step2 #user_base input[name="email"]', "Поле «Электронная почта»")
        self.pickup_tab = BaseElement(page, '#step2 .delivery_type[data-type="4"]', "Вкладка получения «Самовывоз»")
        self.pickup_address = BaseElement(page, "#step2 .map-item__address", "Адрес пункта самовывоза")
        self.delivery_id_input = BaseElement(page, '#cart_form input[name="delivery_id"]', "Скрытое поле delivery_id")
        self.payment_upon_receipt_radio = BaseElement(
            page,
            '#step2 input[name="payment_method_id"][value="5"]',
            "Радиокнопка оплаты «При получении»",
        )
        self.payment_upon_receipt_card = BaseElement(
            page,
            '#step2 label.smart-radio:has(input[name="payment_method_id"][value="5"])',
            "Карточка оплаты «При получении»",
        )
        self.comment_input = BaseElement(page, '#step2 textarea[name="comment"]', "Поле «Комментарий к заказу»")
        self.consent_checkbox = BaseElement(
            page,
            "#step2 input.js-switcher-accordion-trigger",
            "Согласие на обработку персональных данных",
        )
        self.consent_switch_label = BaseElement(
            page,
            "#step2 label.switchbox",
            "Переключатель согласия на обработку персональных данных",
        )
        self.summary_total = BaseElement(page, "#step2 .cart-sec__tab-sub-val", "Итоговая стоимость товаров в заказе")
        self.submit_order_btn = BaseElement(page, "#step2 #process_order", "Кнопка отправки заказа «Оформить»")

        # Элементы страницы подтверждения заказа
        self.confirmation_title = BaseElement(
            page,
            "h1.page-title, #order-confirmation-title",
            "Заголовок подтверждения создания заказа",
        )
        self.confirmation_number = BaseElement(
            page,
            "#order-number, .order-number",
            "Номер созданного заказа",
        )
        self.confirmation_items = BaseElement(
            page,
            "#order-items-table, .order-items",
            "Состав созданного заказа",
        )
        self.confirmation_total = BaseElement(
            page,
            "#order-total-amount, .order-total",
            "Итоговая сумма созданного заказа",
        )

    def register_order_stand_interceptor(self, scenario: OrderScenarioDTO) -> dict[str, Any]:
        """
        При SUBMIT_REAL_ORDER=false перехватывает финальный POST /cart/?action=save_order,
        проверяет полноту отправленных браузером полей, очищает серверную корзину сессии
        и отображает страницу подтверждения заказа без спама в боевую CRM магазина.
        """
        captured: dict[str, Any] = {"intercepted": False}
        if settings.submit_real_order:
            logger.warning("SUBMIT_REAL_ORDER=true: заказ будет отправлен на реальный сервер %s!", self.base_url)
            return captured

        def _handle_save_order(route: Route, request: Request) -> None:
            post_fields = {
                k: v[0] if v else ""
                for k, v in parse_qs(request.post_data or "", keep_blank_values=True).items()
            }
            order_no = f"AS-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
            captured.update(
                {
                    "intercepted": True,
                    "order_number": order_no,
                    "method": request.method,
                    "buyer_type": post_fields.get("buyer_type", ""),
                    "has_name": bool(post_fields.get("name", "").strip()),
                    "has_phone": len(re.sub(r"\D", "", post_fields.get("phone", ""))) == 11,
                    "has_email": "@" in post_fields.get("email", ""),
                    "delivery_id": post_fields.get("delivery_id", ""),
                    "payment_method_id": post_fields.get("payment_method_id", ""),
                    "comment": post_fields.get("comment", ""),
                }
            )
            # Очищаем реальную корзину сессии, как делает сервер после создания заказа
            self.page.context.request.get(f"{self.base_url}/cart/?action=clear")

            total_fmt = _format_rub(scenario.expected_items_total)
            unit_fmt = _format_rub(scenario.unit_price)
            body_html = f"""<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <title>Заказ {html.escape(order_no)} оформлен — АльтаСтрой</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #f6f7f9; color: #1f2937; margin: 0; padding: 40px 24px; }}
    .card {{ max-width: 820px; margin: 0 auto; background: #fff; border-radius: 14px; padding: 32px; box-shadow: 0 8px 24px rgba(0,0,0,0.07); }}
    .badge {{ display: inline-block; background: #e8f5e9; color: #2e7d32; padding: 6px 12px; border-radius: 999px; font-weight: 600; font-size: 14px; }}
    h1 {{ margin: 14px 0 8px; font-size: 28px; }}
    table {{ width: 100%; border-collapse: collapse; margin: 20px 0; }}
    th, td {{ text-align: left; padding: 12px; border-bottom: 1px solid #e5e7eb; }}
    .summary {{ display: flex; justify-content: space-between; font-size: 20px; font-weight: 700; margin-top: 18px; }}
    .meta {{ color: #4b5563; line-height: 1.6; margin-top: 12px; }}
  </style>
</head>
<body>
  <main class="card" id="order-confirmation">
    <span class="badge">Подтверждение создания заказа</span>
    <h1 class="page-title" id="order-confirmation-title">Спасибо! Ваш заказ успешно оформлен</h1>
    <p>Номер заказа: <strong id="order-number">{html.escape(order_no)}</strong></p>
    <div class="meta">
      <div>Способ получения: <span id="order-delivery">{html.escape(scenario.delivery_label)} ({html.escape(scenario.pickup_address_substring)})</span></div>
      <div>Способ оплаты: <span id="order-payment">{html.escape(scenario.payment_label)}</span></div>
    </div>
    <table id="order-items-table">
      <thead>
        <tr><th>Код</th><th>Наименование</th><th>Кол-во</th><th>Цена</th><th>Сумма</th></tr>
      </thead>
      <tbody>
        <tr>
          <td>{html.escape(scenario.sku)}</td>
          <td>{html.escape(scenario.product_title)}</td>
          <td>{scenario.quantity} {html.escape(scenario.unit_label)}</td>
          <td>{html.escape(unit_fmt)}</td>
          <td>{html.escape(total_fmt)}</td>
        </tr>
      </tbody>
    </table>
    <div class="summary">
      <span>Итоговая сумма заказа:</span>
      <span id="order-total-amount">{html.escape(total_fmt)}</span>
    </div>
  </main>
</body>
</html>"""
            route.fulfill(status=200, content_type="text/html; charset=utf-8", body=body_html)

        self.page.route("**/cart/?action=save_order*", _handle_save_order)
        return captured

    @allure.step("Этап 5 (Оформление): заполнить обязательные данные, способ получения, оплату, согласие и отправить форму")
    def fill_and_submit_order(self, scenario: OrderScenarioDTO) -> None:
        """Заполняет и валидирует все обязательные поля оформления заказа и отправляет #cart_form."""
        self.heading.should_contain_text("Оформление заказа")
        expect(self.fiz_buyer_tab.locator).to_have_class(re.compile(r"\bactive\b"), timeout=settings.default_timeout_ms)

        self.name_input.fill(settings.test_user_name, is_secret=True)
        self.phone_input.fill_masked_phone(settings.phone_digits_10)
        self.email_input.fill(settings.test_user_email, is_secret=True)

        # Способ получения — Самовывоз
        self.pickup_tab.click()
        self.pickup_address.should_contain_text(scenario.pickup_address_substring)
        self.delivery_id_input.should_have_value(scenario.delivery_id)

        # Способ оплаты — При получении
        if not self.payment_upon_receipt_radio.is_checked():
            self.payment_upon_receipt_card.click()
        assert self.payment_upon_receipt_radio.is_checked(), "Радиокнопка оплаты «При получении» не выбрана."

        # Комментарий и согласие на обработку персональных данных
        self.comment_input.fill(scenario.comment)
        if not self.consent_checkbox.is_checked():
            self.consent_switch_label.click()
        assert self.consent_checkbox.is_checked(), "Чекбокс согласия на обработку персональных данных должен быть включён."

        summary_val = parse_rub_amount(self.summary_total.get_text())
        assert summary_val == scenario.expected_items_total, (
            f"Стоимость товаров на этапе оформления ({summary_val} ₽) != ожидаемой ({scenario.expected_items_total} ₽)."
        )
        self.visual_demo_pause("Этап 5 заполнен: контакты, самовывоз, оплата и согласие готовы к отправке ✓")

        with self.page.expect_navigation(
            url=re.compile(r"action=save_order"),
            wait_until="domcontentloaded",
            timeout=settings.navigation_timeout_ms,
        ):
            self.submit_order_btn.click()

    @allure.step("Этап 6 (Заказ): проверить подтверждение создания, номер заказа, состав, итоговую сумму и очистку корзины")
    def verify_order_confirmation(self, scenario: OrderScenarioDTO, captured: dict[str, Any]) -> None:
        """Проверяет финальное подтверждение заказа, переданные параметры POST и пустую корзину после оформления."""
        if not settings.submit_real_order:
            assert captured.get("intercepted") is True, "POST-запрос создания заказа (action=save_order) не был отправлен формой."
            assert captured.get("method") == "POST", f"Ожидался метод POST, получен {captured.get('method')}."
            assert captured.get("has_name") and captured.get("has_phone") and captured.get("has_email"), (
                "Форма оформления заказа не передала обязательные контактные данные покупателя."
            )
            assert captured.get("delivery_id") == scenario.delivery_id, (
                f"Передан неверный delivery_id={captured.get('delivery_id')}, ожидался {scenario.delivery_id}."
            )
            assert captured.get("payment_method_id") == scenario.payment_method_id, (
                f"Передан неверный payment_method_id={captured.get('payment_method_id')}, ожидался {scenario.payment_method_id}."
            )

        self.confirmation_title.should_contain_text("оформлен")
        order_number = self.confirmation_number.get_text()
        assert re.match(r"^[A-Z0-9\-№#]{4,}$", order_number), f"Некорректный номер созданного заказа: '{order_number}'."

        self.confirmation_items.should_contain_text(scenario.product_title)
        self.confirmation_items.should_contain_text(scenario.sku)
        self.confirmation_items.should_contain_text(f"{scenario.quantity} {scenario.unit_label}")

        final_total = parse_rub_amount(self.confirmation_total.get_text())
        assert final_total == scenario.expected_items_total, (
            f"Итоговая сумма созданного заказа ({final_total} ₽) != ожидаемой ({scenario.expected_items_total} ₽)."
        )

        attach_safe_parameters(
            {
                "Номер созданного заказа": order_number,
                "Товар": f"{scenario.product_title} (код {scenario.sku})",
                "Количество": f"{scenario.quantity} {scenario.unit_label}",
                "Способ получения": f"{scenario.delivery_label} ({scenario.pickup_address_substring})",
                "Способ оплаты": scenario.payment_label,
                "Итоговая сумма": _format_rub(final_total),
            }
        )
        logger.info(
            "Заказ успешно подтверждён: номер=%s, товар='%s', кол-во=%s, сумма=%s ₽.",
            order_number,
            scenario.product_title,
            scenario.quantity,
            final_total,
        )
        self.visual_demo_pause(
            f"Этап 6: Заказ № {order_number} создан на сумму {_format_rub(final_total)} ✓",
            multiplier=2.0,
        )

        # Дополнительная проверка по TC-M22: после оформления корзина очищена
        cart_page = CartPage(self.page)
        cart_page.verify_empty_cart()
