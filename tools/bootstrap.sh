#!/bin/bash
# Первичная настройка проекта «Велобайк» на хостинге Reg.ru.
#
# Запускать на сервере из каталога сайта:
#     bash tools/bootstrap.sh
#
# Скрипт можно запускать повторно: существующий venv и .env он не трогает.
# Секреты печатаются один раз в конце — запишите их.

set -u

SITE="$HOME/www/xn--80aeamwjrexmd4d.xn--p1ai"
PY="/opt/python/python-3.14/bin/python"
VENV="$HOME/velobikeenv"

ok()   { printf '\n[ OK ] %s\n' "$1"; }
fail() { printf '\n[FAIL] %s\n' "$1"; exit 1; }

printf '=== Настройка проекта «Велобайк» ===\n'

# --- 1. Проверка каталога и интерпретатора --------------------------------
[ -d "$SITE" ] || fail "нет каталога $SITE"
[ -x "$PY" ]    || fail "нет интерпретатора $PY"
cd "$SITE" || fail "не удалось перейти в $SITE"
ok "каталог сайта: $(pwd)"
"$PY" -V || fail "Python не запускается"
ok "интерпретатор: $PY"

# --- 2. Виртуальное окружение ---------------------------------------------
if [ -x "$VENV/bin/python" ]; then
    ok "venv уже существует: $VENV"
else
    printf '\nСоздаю venv в %s ...\n' "$VENV"
    "$PY" -m venv "$VENV" || fail "не удалось создать venv"
    ok "venv создан: $VENV"
fi

# shellcheck disable=SC1091
source "$VENV/bin/activate" || fail "не удалось активировать venv"
ok "активен: $(which python)"

# --- 3. Зависимости -------------------------------------------------------
printf '\nОбновляю pip ...\n'
pip install --upgrade pip --quiet || fail "pip не обновился"

printf '\nСтавлю зависимости из requirements.txt ...\n'
if ! pip install -r requirements.txt; then
    fail "зависимости не установились. Скорее всего, для Python 3.14 нет готовых пакетов: переключите версию в панели на 3.12"
fi

python - <<'CHECK' || fail "пакеты не импортируются"
import fastapi, a2wsgi, pydantic
print(f"fastapi {fastapi.__version__}")
print(f"a2wsgi  {getattr(a2wsgi, '__version__', 'ok')}")
print(f"pydantic {pydantic.VERSION}")
CHECK
ok "зависимости на месте"

# --- 4. Каталог данных ----------------------------------------------------
mkdir -p data || fail "не удалось создать data"
[ -w data ] || fail "каталог data недоступен на запись"
ok "data доступен на запись"

# --- 5. Файл .env ---------------------------------------------------------
NEW_ENV=0
if [ -f .env ]; then
    ok ".env уже есть — оставляю как есть"
else
    SECRET=$(python -c "import secrets; print(secrets.token_urlsafe(32))") || fail "секрет не сгенерирован"
    PASS=$(python -c "import secrets; print(secrets.token_urlsafe(9))") || fail "пароль не сгенерирован"

    cat > .env <<ENVFILE
# Создано tools/bootstrap.sh. Пароль и секрет можно сменить.
ADMIN_PASSWORD=$PASS
SESSION_SECRET=$SECRET
SESSION_HOURS=12
COOKIE_SECURE=1
FORCE_HTTPS=1

LLM_MODE=demo
DEMO_SCENARIO=ok
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_MODEL=deepseek-chat
LLM_API_KEY=
LLM_TIMEOUT=60
LLM_MAX_TOKENS=300
LLM_TEMPERATURE=0.2

DAILY_LIMIT=5
DB_PATH=data/app.db
ENVFILE

    chmod 600 .env || fail "не удалось выставить права на .env"
    NEW_ENV=1
    ok ".env создан, права 600"
fi

# --- 6. Самопроверка ------------------------------------------------------
printf '\n=== Самопроверка ===\n'
python tools/server_check.py
CHECK_STATUS=$?

# --- 7. Итог --------------------------------------------------------------
printf '\n==============================================================\n'
if [ "$NEW_ENV" -eq 1 ]; then
    printf 'Запишите данные для входа в /admin:\n\n'
    printf '    пароль: %s\n' "$PASS"
    printf '    секрет: %s\n' "$SECRET"
    printf '\nФайл: %s/.env\n' "$(pwd)"
else
    printf 'Данные входа — в существующем .env\n'
fi

printf '\nДальше:\n'
printf '    touch .restart-app\n'
printf '    затем открыть https://xn--80aeamwjrexmd4d.xn--p1ai/\n'
printf '==============================================================\n'

if [ "$CHECK_STATUS" -ne 0 ]; then
    printf '\nВНИМАНИЕ: самопроверка нашла замечания (см. выше).\n'
    exit 1
fi

printf '\nГотово.\n'
