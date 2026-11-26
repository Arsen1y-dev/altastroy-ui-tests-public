"""Общие переиспользуемые шаги авторизации и подготовки чистой сессии покупателя (п. 04 и п. 05 ТЗ)."""

from __future__ import annotations

import allure
import pytest
from playwright.sync_api import Page

from core.config import settings
from ui.pages.cart_checkout_page import CartPage
from ui.pages.login_page import LoginPage


def require_configured_account() -> None:
    """Проверяет наличие учётных данных выделенного аккаунта в окружении (.env)."""
    if not settings.test_user_email or not settings.test_user_password:
        pytest.fail(
            "Не заданы ALTASTROY_TEST_EMAIL / ALTASTROY_TEST_PASSWORD в локальном файле .env "
            "(предусловие п. 05 ТЗ: подготовить аккаунт для доступного способа входа)."
        )


def open_login_dialog(page: Page, start_path: str = "/catalog/linoleum/") -> LoginPage:
    """Открывает публичную страницу магазина и вызывает модальное окно входа."""
    login_page = LoginPage(page)
    login_page.open(start_path)
    login_page.open_dialog()
    return login_page


@allure.step("Этап 1 (Вход): авторизоваться под выделенным аккаунтом и убедиться в чистоте корзины")
def authenticate_and_prepare_clean_cart(page: Page, start_path: str = "/catalog/linoleum/") -> LoginPage:
    """
    Выполняет вход покупателя по email + паролю, проверяет появление личного кабинета
    и сбрасывает возможные остатки серверной корзины аккаунта от прошлых запусков (п. 05 ТЗ).
    """
    require_configured_account()
    login_page = open_login_dialog(page, start_path=start_path)
    login_page.submit_credentials(settings.test_user_email, settings.test_user_password)
    login_page.wait_for_authenticated_header()

    cart_page = CartPage(page)
    cart_page.reset_server_cart_if_needed()
    return login_page
