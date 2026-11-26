"""Page Object окна авторизации и личного кабинета покупателя (п. 02 и п. 04 ТЗ)."""

from __future__ import annotations

import allure
from playwright.sync_api import Page, TimeoutError as PlaywrightTimeoutError, expect

from core.config import settings
from core.logger import logger, mask_sensitive_text
from ui.elements.base_element import BaseElement
from ui.pages.base_page import BasePage


class LoginPage(BasePage):
    """Инкапсулирует локаторы и сценарии работы с модальным окном входа #js-sign-in и кабинетом /account/."""

    def __init__(self, page: Page) -> None:
        super().__init__(page)
        self.dialog = BaseElement(page, "#js-sign-in", "Модальное окно входа")
        self.email = BaseElement(page, '#js-sign-in input[name="username"]', "Поле логина (Email)")
        self.password = BaseElement(page, '#js-sign-in input[name="password"]', "Поле пароля")
        self.submit = BaseElement(page, "#js-sign-in #sign-submit", "Кнопка «Войти»")
        self.error_label = BaseElement(page, "#js-sign-in .label__error", "Сообщение об ошибке входа")
        self.profile_email = BaseElement(
            page,
            'main input[name="email"], .main input[name="email"]',
            "Поле Email в профиле покупателя",
        )

    @allure.step("Открыть модальное окно входа")
    def open_dialog(self) -> None:
        """Открывает диалог входа кликом по иконке профиля в шапке и ждёт видимости полей."""
        self.header.guest_profile.click()
        try:
            self.dialog.locator.first.wait_for(state="visible", timeout=2500)
        except PlaywrightTimeoutError:
            logger.debug("Повторный клик по кнопке профиля после завершения инициализации обработчика модальных окон.")
            self.header.guest_profile.click()
        self.dialog.wait_for_visible()
        self.email.wait_for_visible()
        self.password.wait_for_visible()

    @allure.step("Проверить маскирование ввода в поле пароля (атрибут type='password')")
    def verify_password_field_masked(self) -> None:
        """Подтверждает, что браузер скрывает вводимые символы пароля."""
        expect(self.password.locator).to_have_attribute("type", "password", timeout=settings.default_timeout_ms)

    def submit_credentials(self, identifier: str, password: str) -> None:
        """Вводит идентификатор и пароль (с маскированием секретов в логах и Allure) и нажимает «Войти»."""
        with allure.step("Ввести учётные данные и отправить форму входа"):
            self.email.fill(identifier, is_secret=True)
            self.password.fill(password, is_secret=True)
            self.submit.click()

    @allure.step("Дождаться успешной авторизации пользователя в шапке сайта")
    def wait_for_authenticated_header(self) -> None:
        """Ожидает появления ссылки на личный кабинет /account/ после успешной отправки формы входа."""
        self.header.account.wait_for_visible(timeout_ms=settings.navigation_timeout_ms)

    def verify_positive_login_and_session(self, expected_email: str) -> None:
        """
        Подтверждает успешный вход, переход в личный кабинет /account/,
        сохранение сессии после обновления страницы и принадлежность кабинета нужному пользователю (п. 02 ТЗ).
        """
        self.wait_for_authenticated_header()
        with allure.step("Перейти в личный кабинет, обновить страницу и подтвердить сессию нужного пользователя"):
            self.header.account.click()
            self.verify_url_contains("/account/")
            self.page.reload(wait_until="domcontentloaded", timeout=settings.navigation_timeout_ms)
            self.header.account.wait_for_visible()
            actual_email = self.profile_email.get_input_value()
            assert actual_email.casefold() == expected_email.casefold(), (
                f"Сессия принадлежит другому пользователю: ожидался {mask_sensitive_text(expected_email)}, "
                f"фактический {mask_sensitive_text(actual_email)}."
            )
            logger.info("Сессия авторизованного пользователя успешно подтверждена после перезагрузки /account/.")
            self.visual_demo_pause("Результат: кабинет покупателя открыт, сессия сохранена ✓")

    @allure.step("Проверить отказ во входе, ожидаемую ошибку и отсутствие авторизованной сессии")
    def verify_login_rejected(self, validation_mode: str, expected_error_pattern: str | None) -> None:
        """
        Проверяет негативный исход входа (п. 02 ТЗ):
        - отказ во входе (окно входа остаётся открытым);
        - отображение ожидаемой ошибки (HTML5-валидация формата email или серверное сообщение .label__error);
        - отсутствие авторизованной сессии (кнопка гостя видима, ссылка /account/ отсутствует).
        """
        pattern = expected_error_pattern or "неверн|ошибк|@"
        try:
            if validation_mode == "html5_email":
                self.page.wait_for_function(
                    """(selector) => {
                        const field = document.querySelector(selector);
                        return Boolean(field && field.validity.typeMismatch && field.validationMessage.length > 0);
                    }""",
                    arg=self.email.selector,
                    timeout=settings.default_timeout_ms,
                )
                validation_msg = self.email.locator.evaluate("el => el.validationMessage")
                logger.info("Зафиксирована браузерная ошибка формата email: '%s'", validation_msg)
            else:
                self.page.wait_for_function(
                    """({selector, pattern}) => {
                        const errs = [...document.querySelectorAll(selector)].filter(
                            el => el && el.getClientRects().length > 0
                        );
                        return errs.some(el => new RegExp(pattern, 'iu').test(el.textContent || ''));
                    }""",
                    arg={"selector": self.error_label.selector, "pattern": pattern},
                    timeout=settings.default_timeout_ms,
                )
                err_text = self.error_label.get_text()
                logger.info("Зафиксировано сообщение об отказе во входе: '%s'", mask_sensitive_text(err_text))
        except PlaywrightTimeoutError as exc:
            msg = (
                f"[ДИАГНОСТИКА АВТОРИЗАЦИИ] Не появилась ожидаемая ошибка входа "
                f"(режим='{validation_mode}', шаблон='{pattern}'). URL: {mask_sensitive_text(self.page.url)}"
            )
            logger.error(msg)
            raise AssertionError(msg) from exc

        self.dialog.wait_for_visible()
        self.header.guest_profile.wait_for_visible()
        expect(self.header.account.locator).not_to_be_visible(timeout=settings.default_timeout_ms)
        self.visual_demo_pause("Результат: во входе отказано, ошибка показана, сессии нет ✓")
