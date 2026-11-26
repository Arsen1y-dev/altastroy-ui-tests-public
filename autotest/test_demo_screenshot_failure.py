"""Демонстрация автоматического скриншота при падении UI-теста."""

import allure
from playwright.sync_api import Page, expect


@allure.title("Демонстрация Allure — преднамеренное падение проверки корзины")
def test_demo_screenshot_failure(page: Page) -> None:
    page.set_content(
        '<main lang="ru"><h1>Учебная корзина</h1>'
        '<p role="status">Товаров в корзине: 1</p></main>'
    )
    expect(page.get_by_role("status")).to_have_text(
        "Товаров в корзине: 0", timeout=3000
    )
