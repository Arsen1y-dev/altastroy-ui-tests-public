#!/bin/bash
set -euo pipefail

cd -- "$(dirname -- "$0")"

venv_python="$PWD/.venv/bin/python"
if [[ ! -x "$venv_python" ]]; then
    python3.12 -m venv .venv
fi
if ! "$venv_python" -c 'import allure, dotenv, playwright, pytest' 2>/dev/null; then
    "$venv_python" -m pip install -r requirements.txt
    "$venv_python" -m playwright install chromium
fi

if [[ ${1:-} == --collect-only ]]; then
    exec "$venv_python" -m pytest -o addopts= --collect-only -q autotest
fi

if ! command -v allure >/dev/null 2>&1; then
    export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
fi

mkdir -p allure-results allure-report
run_id="$(date +%Y%m%d-%H%M%S)-$$"
results="allure-results/altastroy-$run_id"
report="allure-report/altastroy-$run_id"

status=0
"$venv_python" -m pytest -o addopts= -v --allure-no-capture --alluredir="$results" autotest "$@" || status=$?

if command -v allure >/dev/null 2>&1; then
    if allure generate --single-file "$results" -o "$report"; then
        printf '\nAllure: %s/%s/index.html\n' "$PWD" "$report"
        if [[ "${HEADLESS:-false}" != "true" && "${OPEN_REPORT:-true}" != "false" ]]; then
            open "$PWD/$report/index.html" || true
        fi
    else
        printf '\nНе удалось создать HTML-отчёт. Результаты: %s/%s\n' "$PWD" "$results" >&2
        if [[ $status == 0 ]]; then status=1; fi
    fi
else
    printf '\nAllure CLI не найден. Результаты: %s/%s\n' "$PWD" "$results" >&2
    if [[ $status == 0 ]]; then status=1; fi
fi
exit "$status"
