"""Управление браузерной сессией Playwright: чистый контекст, визуальный режим демонстрации и изоляция (п. 04 и 05 ТЗ)."""

from __future__ import annotations

import json
from playwright.sync_api import Browser, BrowserContext, Page, Playwright, sync_playwright

from core.config import settings
from core.logger import logger

_DEMO_HUD_INIT_SCRIPT = """
(testTitle) => {
    window.__agyTestTitle = testTitle || '';
    window.__agyShowStep = (stepText) => {
        try {
            if (!document || !document.documentElement) return;
            let host = document.getElementById('agy-demo-hud-host');
            if (!host) {
                host = document.createElement('agy-demo-hud');
                host.id = 'agy-demo-hud-host';
                host.style.cssText = 'position:fixed;left:16px;bottom:16px;z-index:2147483647;pointer-events:none;';
                const root = host.attachShadow({ mode: 'open' });
                root.innerHTML = `
                    <style>
                        .box {
                            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
                            background: rgba(15, 23, 42, 0.92);
                            color: #f8fafc;
                            padding: 12px 16px;
                            border-radius: 12px;
                            border-left: 5px solid #38bdf8;
                            box-shadow: 0 10px 28px rgba(0, 0, 0, 0.32);
                            max-width: 580px;
                            line-height: 1.4;
                            backdrop-filter: blur(6px);
                        }
                        .test { font-size: 12px; font-weight: 700; color: #38bdf8; text-transform: uppercase; letter-spacing: 0.04em; }
                        .step { font-size: 15px; font-weight: 600; margin-top: 4px; color: #ffffff; }
                    </style>
                    <div class="box">
                        <div class="test" id="t"></div>
                        <div class="step" id="s"></div>
                    </div>
                `;
                document.documentElement.appendChild(host);
            }
            const sr = host.shadowRoot;
            if (sr) {
                sr.getElementById('t').textContent = window.__agyTestTitle || 'Автотест Playwright';
                sr.getElementById('s').textContent = stepText || '';
            }
        } catch (_) {}
    };
    if (document.readyState !== 'loading') {
        window.__agyShowStep('Загрузка страницы...');
    } else {
        document.addEventListener('DOMContentLoaded', () => window.__agyShowStep('Страница открыта'));
    }
}
"""


class BrowserSessionManager:
    """Отвечает за запуск выбранного браузера и создание изолированного контекста для каждого теста."""

    def __init__(self) -> None:
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None

    def start_browser(self) -> Browser:
        """Запускает браузер Playwright согласно настройкам (chromium, firefox, webkit)."""
        self._playwright = sync_playwright().start()
        browser_name = settings.browser

        if browser_name not in ("chromium", "firefox", "webkit"):
            raise ValueError(
                f"Неподдерживаемый браузер '{browser_name}'. Допустимые значения: chromium, firefox, webkit."
            )

        launcher = getattr(self._playwright, browser_name)
        launch_kwargs: dict[str, object] = {
            "headless": settings.headless,
            "slow_mo": settings.slow_mo_ms,
        }
        if not settings.headless and browser_name == "chromium":
            launch_kwargs["args"] = [
                "--window-position=40,40",
                "--window-size=1400,880",
            ]

        logger.info(
            "Запуск браузера Playwright: browser=%s, headless=%s, slow_mo=%sms",
            browser_name,
            settings.headless,
            settings.slow_mo_ms,
        )
        self._browser = launcher.launch(**launch_kwargs)  # type: ignore[arg-type]
        return self._browser

    def create_isolated_page(self, test_label: str = "") -> tuple[BrowserContext, Page]:
        """
        Создаёт чистый BrowserContext и Page.
        Гарантирует отсутствие cookies, localStorage и sessionStorage от предыдущих запусков (п. 05 Предусловия).
        В видимом режиме (HEADLESS=false) подключает ненавязчивую плашку текущего шага для демонстрации.
        """
        if self._browser is None:
            self.start_browser()
        assert self._browser is not None

        viewport = {"width": 1360, "height": 800} if not settings.headless else {"width": 1440, "height": 900}
        context = self._browser.new_context(
            viewport=viewport,
            ignore_https_errors=True,
        )
        context.clear_cookies()
        context.set_default_timeout(settings.default_timeout_ms)
        context.set_default_navigation_timeout(settings.navigation_timeout_ms)

        if not settings.headless:
            context.add_init_script(f"({_DEMO_HUD_INIT_SCRIPT})({json.dumps(test_label, ensure_ascii=False)});")

        page = context.new_page()
        if not settings.headless:
            page.bring_to_front()

        logger.debug(
            "Создана изолированная браузерная сессия (default_timeout=%sms, nav_timeout=%sms)",
            settings.default_timeout_ms,
            settings.navigation_timeout_ms,
        )
        return context, page

    def stop_browser(self) -> None:
        """Корректно закрывает браузер и останавливает движок Playwright."""
        if self._browser is not None:
            logger.info("Закрытие браузера Playwright (%s)", settings.browser)
            self._browser.close()
            self._browser = None
        if self._playwright is not None:
            self._playwright.stop()
            self._playwright = None
