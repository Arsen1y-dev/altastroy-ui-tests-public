"""DTO моделей тестовых данных и загрузчик параметризованных наборов с подстановкой переменных окружения (п. 02–05 ТЗ)."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass

from core.config import settings

_ENV_PLACEHOLDER_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def resolve_placeholders(raw_value: str) -> str:
    """Подставляет значения переменных окружения вида ${VAR_NAME}, не храня секреты в JSON/коде."""
    mapping = {
        "ALTASTROY_TEST_EMAIL": settings.test_user_email,
        "ALTASTROY_TEST_PASSWORD": settings.test_user_password,
        "ALTASTROY_TEST_NAME": settings.test_user_name,
        "ALTASTROY_TEST_PHONE": settings.test_user_phone,
    }

    def _repl(match: re.Match[str]) -> str:
        var_name = match.group(1)
        return mapping.get(var_name, os.getenv(var_name, ""))

    return _ENV_PLACEHOLDER_RE.sub(_repl, raw_value)


@dataclass(frozen=True)
class AuthCaseDTO:
    """Набор данных одной проверки авторизации (вид идентификатора, входные данные, ожидаемый результат, ID кейса)."""

    case_id: str
    title: str
    scenario: str
    identifier_type: str
    error_class: str
    error_class_label: str
    identifier_input: str
    password_input: str
    expected_result: str
    validation_mode: str
    expected_error_pattern: str | None = None
    check_password_masking: bool = False

    @property
    def is_positive(self) -> bool:
        return self.validation_mode == "success"

    @property
    def requires_configured_account(self) -> bool:
        return "${ALTASTROY_TEST_" in self.identifier_input or "${ALTASTROY_TEST_" in self.password_input

    @property
    def resolved_identifier(self) -> str:
        return resolve_placeholders(self.identifier_input)

    @property
    def resolved_password(self) -> str:
        return resolve_placeholders(self.password_input)


@dataclass(frozen=True)
class CatalogScenarioDTO:
    """Тестовые данные проверки каталога и карточки из первого отчёта (TC-M01)."""

    case_id: str
    path: str
    category_title: str
    product_path: str
    product_title: str
    sku: str


@dataclass(frozen=True)
class OrderScenarioDTO:
    """Тестовые данные сквозного сценария создания заказа (TC-M22, п. 03 ТЗ)."""

    case_id: str
    title: str
    search_query: str
    product_path: str
    product_title: str
    sku: str
    expected_brand: str
    unit_label: str
    unit_price: int
    quantity: int
    delivery_id: str
    delivery_label: str
    pickup_address_substring: str
    payment_method_id: str
    payment_label: str
    comment: str

    @property
    def expected_items_total(self) -> int:
        return self.unit_price * self.quantity


@dataclass(frozen=True)
class TestDataBundle:
    """Полный пакет входных данных проекта автотестов."""

    auth: tuple[AuthCaseDTO, ...]
    catalog: CatalogScenarioDTO
    e2e_order: OrderScenarioDTO

    @property
    def positive_auth_cases(self) -> tuple[AuthCaseDTO, ...]:
        return tuple(c for c in self.auth if c.is_positive)

    @property
    def negative_auth_cases(self) -> tuple[AuthCaseDTO, ...]:
        return tuple(c for c in self.auth if not c.is_positive)


def load_test_data() -> TestDataBundle:
    """Загружает наборы данных из JSON и валидирует ограничение ТЗ (не более 10 проверок авторизации суммарно)."""
    raw = json.loads(settings.data_source_path.read_text(encoding="utf-8"))
    cases = tuple(AuthCaseDTO(**item) for item in raw["auth"])

    if len(cases) > 10:
        raise ValueError(
            f"Нарушено ограничение п. 02 ТЗ: проверок авторизации суммарно должно быть не более 10 (сейчас {len(cases)})."
        )
    if len({case.case_id for case in cases}) != len(cases):
        raise ValueError("Все наборы авторизации должны иметь уникальные case_id.")

    return TestDataBundle(
        auth=cases,
        catalog=CatalogScenarioDTO(**raw["catalog"]),
        e2e_order=OrderScenarioDTO(**raw["e2e_order"]),
    )
