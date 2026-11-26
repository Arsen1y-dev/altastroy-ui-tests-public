"""Конфигурация проекта и загрузка переменных окружения (п. 04, 05, 06 ТЗ)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env", override=False)


def _extract_phone_digits_10(raw_phone: str) -> str:
    """Извлекает 10 цифр российского номера (без префикса +7/8) для ввода в поле с маской."""
    digits = re.sub(r"\D", "", raw_phone or "")
    if len(digits) == 11 and digits[0] in ("7", "8"):
        return digits[1:]
    if len(digits) == 10:
        return digits
    return "9990000000"


@dataclass(frozen=True)
class Settings:
    """Настройки тестовой среды, тайм-аутов, источника данных и секретов тестового аккаунта."""

    base_url: str
    browser: str
    headless: bool
    slow_mo_ms: int
    demo_pause_ms: int
    default_timeout_ms: int
    navigation_timeout_ms: int
    log_level: str
    data_source_path: Path
    submit_real_order: bool
    test_user_email: str
    test_user_password: str
    test_user_name: str
    test_user_phone: str
    supported_auth_methods: str = "email+password (вход по телефону на сайте отсутствует)"

    @property
    def phone_digits_10(self) -> str:
        """Возвращает 10 цифр телефона для маски +7 (999) 999-99-99."""
        return _extract_phone_digits_10(self.test_user_phone)

    @property
    def formatted_masked_phone_input(self) -> str:
        """Возвращает телефон в формате маски сайта +7 (XXX) XXX-XX-XX."""
        d = self.phone_digits_10
        return f"+7 ({d[:3]}) {d[3:6]}-{d[6:8]}-{d[8:10]}"

    @property
    def secret_values(self) -> list[str]:
        """Возвращает список действующих секретов и контактов для автоматического маскирования в логах и Allure."""
        candidates = {
            self.test_user_password,
            self.test_user_email,
            self.test_user_phone,
            self.phone_digits_10,
            self.formatted_masked_phone_input,
        }
        if self.test_user_email and "@" in self.test_user_email:
            candidates.add(self.test_user_email.split("@", 1)[0])
        return sorted((val for val in candidates if val and len(val) >= 4), key=len, reverse=True)


settings = Settings(
    base_url=os.getenv("ALTASTROY_BASE_URL", "https://altastroy-nn.ru").rstrip("/"),
    browser=os.getenv("BROWSER", "chromium").lower().strip(),
    headless=os.getenv("HEADLESS", "false").lower().strip() in ("true", "1", "yes"),
    slow_mo_ms=int(os.getenv("SLOW_MO_MS", "1100")),
    demo_pause_ms=int(os.getenv("DEMO_PAUSE_MS", "1500")),
    default_timeout_ms=int(os.getenv("DEFAULT_TIMEOUT_MS", "15000")),
    navigation_timeout_ms=int(os.getenv("NAVIGATION_TIMEOUT_MS", "30000")),
    log_level=os.getenv("LOG_LEVEL", "INFO").upper().strip(),
    data_source_path=PROJECT_ROOT / os.getenv("DATA_SOURCE_PATH", "autotest/data/test_data.json"),
    submit_real_order=os.getenv("SUBMIT_REAL_ORDER", "false").lower().strip() in ("true", "1", "yes"),
    test_user_email=os.getenv("ALTASTROY_TEST_EMAIL", "").strip(),
    test_user_password=os.getenv("ALTASTROY_TEST_PASSWORD", ""),
    test_user_name=os.getenv("ALTASTROY_TEST_NAME", "Тестовый Покупатель").strip(),
    test_user_phone=os.getenv("ALTASTROY_TEST_PHONE", "+79990000000").strip(),
)
