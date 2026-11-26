"""
Параметризованные автотесты авторизации на сайте «АльтаСтрой» (п. 02 ТЗ).
- Доступный способ входа на сайте: email + пароль (вход по телефону на сайте отсутствует).
- Суммарно 7 проверок (1 позитивная + 6 негативных по всем классам ошибок <= 10).
- Каждый набор выполняется и отображается в Allure отдельно, сгруппирован по сценарию и классу ошибки.
"""

from __future__ import annotations

import allure
import pytest
from playwright.sync_api import Page

from autotest.steps.common_steps import open_login_dialog, require_configured_account
from core.config import settings
from core.dto import AuthCaseDTO, load_test_data
from core.reporting import attach_safe_parameters

DATA = load_test_data()


@allure.epic("UI-автотесты интернет-магазина «АльтаСтрой»")
class TestAuthorization:
    """Набор позитивных и негативных проверок авторизации (не более 10 проверок суммарно)."""

    @allure.feature("Позитивные сценарии входа")
    @pytest.mark.auth
    @pytest.mark.positive
    @pytest.mark.parametrize(
        "case",
        [pytest.param(case, id=f"{case.case_id}_{case.identifier_type}") for case in DATA.positive_auth_cases],
    )
    def test_positive_login(self, page: Page, case: AuthCaseDTO) -> None:
        """Проверяет успешный вход по email + паролю, переход в кабинет и сохранение сессии нужного пользователя."""
        if case.requires_configured_account:
            require_configured_account()

        allure.dynamic.story(case.error_class_label)
        allure.dynamic.title(f"{case.case_id} — {case.title} [{case.identifier_type}]")
        allure.dynamic.testcase(case.case_id, name=case.case_id)
        attach_safe_parameters(
            {
                "ID кейса": case.case_id,
                "Сценарий": case.scenario,
                "Вид идентификатора": case.identifier_type,
                "Идентификатор (email)": case.resolved_identifier,
                "Пароль": case.resolved_password,
                "Ожидаемый результат": case.expected_result,
            }
        )

        login_page = open_login_dialog(page, DATA.catalog.path)
        login_page.submit_credentials(case.resolved_identifier, case.resolved_password)
        login_page.verify_positive_login_and_session(settings.test_user_email)

    @allure.feature("Негативные сценарии входа")
    @pytest.mark.auth
    @pytest.mark.negative
    @pytest.mark.parametrize(
        "case",
        [
            pytest.param(case, id=f"{case.case_id}_{case.error_class}")
            for case in DATA.negative_auth_cases
        ],
    )
    def test_negative_login(self, page: Page, case: AuthCaseDTO) -> None:
        """
        Проверяет отказ во входе, ожидаемую ошибку и отсутствие авторизованной сессии
        для каждого применимого класса ошибок (пустой идентификатор, пустой пароль,
        неверный формат, несуществующий аккаунт, неверный пароль).
        """
        if case.requires_configured_account:
            require_configured_account()

        allure.dynamic.story(case.error_class_label)
        allure.dynamic.title(f"{case.case_id} — {case.title} [{case.identifier_type}]")
        allure.dynamic.testcase(case.case_id, name=case.case_id)
        attach_safe_parameters(
            {
                "ID кейса": case.case_id,
                "Сценарий": case.scenario,
                "Класс ошибки": case.error_class_label,
                "Вид идентификатора": case.identifier_type,
                "Идентификатор (email)": case.resolved_identifier,
                "Пароль": case.resolved_password,
                "Ожидаемый результат": case.expected_result,
            }
        )

        login_page = open_login_dialog(page, DATA.catalog.path)
        if case.check_password_masking:
            login_page.verify_password_field_masked()

        login_page.submit_credentials(case.resolved_identifier, case.resolved_password)
        login_page.verify_login_rejected(case.validation_mode, case.expected_error_pattern)
