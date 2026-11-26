"""
Глобальная конфигурация pytest и фикстуры управления браузерной сессией Playwright.
Обеспечивает:
- чистую сессию и корзину перед каждым тестом (п. 05 ТЗ);
- автоматический скриншот при падении или фиксацию причины его недоступности в Allure (п. 06 ТЗ);
- безопасную диагностику места сбоя с маскированием секретов.
"""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
from typing import Any
import pytest
from playwright.sync_api import Page
from core.browser import BrowserSessionManager
from core.config import settings
from core.logger import logger
from core.reporting import attach_failure_diagnostics, attach_screenshot_or_reason


def pytest_sessionstart(session: pytest.Session) -> None:
    """Создаёт файл environment.properties для Allure Report с безопасными параметрами окружения."""
    results_dir = session.config.getoption("allure_report_dir", default=None)
    if not results_dir or session.config.option.collectonly or hasattr(session.config, "workerinput"):
        return
    allure_dir = Path(results_dir)
    allure_dir.mkdir(parents=True, exist_ok=True)
    env_file = allure_dir / "environment.properties"
    env_content = (
        f"Base.URL={settings.base_url}\n"
        f"Browser={settings.browser}\n"
        f"Headless={settings.headless}\n"
        f"Default.Timeout.Ms={settings.default_timeout_ms}\n"
        f"Navigation.Timeout.Ms={settings.navigation_timeout_ms}\n"
        f"Log.Level={settings.log_level}\n"
        f"Supported.Auth.Methods={settings.supported_auth_methods}\n"
        f"Submit.Real.Order={settings.submit_real_order}\n"
    )
    env_file.write_text(env_content, encoding="utf-8")


@pytest.fixture(scope="session")
def browser_manager() -> Generator[BrowserSessionManager, None, None]:
    """Фикстура уровня сессии для управления процессом браузера Playwright."""
    manager = BrowserSessionManager()
    try:
        manager.start_browser()
        yield manager
    finally:
        manager.stop_browser()


@pytest.fixture(scope="function")
def page(request: pytest.FixtureRequest, browser_manager: BrowserSessionManager) -> Generator[Page, None, None]:
    """
    Фикстура уровня теста: создаёт изолированный BrowserContext и Page.
    Сессия, cookies, localStorage и корзина не зависят от предыдущего запуска (п. 05 ТЗ).
    """
    context, current_page = browser_manager.create_isolated_page(test_label=request.node.name)
    request.node._playwright_page = current_page  # Сохраняем ссылку для хука скриншота при падении
    yield current_page

    # Если тест упал, снимаем скриншот ДО закрытия контекста
    rep_call = getattr(request.node, "rep_call", None)
    rep_setup = getattr(request.node, "rep_setup", None)
    failed_report = rep_call if (rep_call and rep_call.failed) else (rep_setup if (rep_setup and rep_setup.failed) else None)

    if failed_report is not None:
        logger.error("Зафиксировано падение теста '%s'. Формирование скриншота и диагностики для Allure...", request.node.name)
        attach_screenshot_or_reason(current_page, request.node.name)
        attach_failure_diagnostics(current_page, request.node.name, str(failed_report.longrepr))

    context.close()


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[Any]) -> Generator[None, Any, None]:
    """Хук pytest для сохранения результата выполнения фаз setup/call на объекте теста."""
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)

    # Если тест упал ещё на этапе setup до создания страницы — фиксируем причину отсутствия скриншота
    if rep.when == "setup" and rep.failed and not hasattr(item, "_playwright_page"):
        attach_screenshot_or_reason(None, item.name)
        attach_failure_diagnostics(None, item.name, str(rep.longrepr))
