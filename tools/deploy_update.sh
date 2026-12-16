#!/usr/bin/env bash
# ==========================================================================
#  Обновление сайта «Велобайк» на хостинге Reg.ru.
#
#  Запуск на сервере, из любой папки:
#      bash deploy_update.sh ~/velobike-deploy.zip
#
#  Что делает:
#    1. проверяет архив;
#    2. сохраняет копию базы (на случай, если заявки понадобятся);
#    3. распаковывает файлы в каталог сайта, не трогая .env и venv;
#    4. по флагу --clean-requests очищает заявки, клиентов и коды;
#    5. перезапускает приложение и проверяет ответы.
#
#  Файл .env не входит в архив и не перезаписывается: настройки остаются
#  те, что уже лежат на сервере.
# ==========================================================================
set -euo pipefail

SITE="${SITE:-$HOME/www/xn--80aeamwjrexmd4d.xn--p1ai}"
ZIP=""
CLEAN=0

for arg in "$@"; do
  case "$arg" in
    --clean-requests) CLEAN=1 ;;
    -*) echo "Неизвестный флаг: $arg" >&2; exit 2 ;;
    *) ZIP="$arg" ;;
  esac
done

if [ -z "$ZIP" ]; then
  ZIP="$HOME/velobike-deploy.zip"
fi

echo "Сайт:   $SITE"
echo "Архив:  $ZIP"

if [ ! -f "$ZIP" ]; then
  echo "ОШИБКА: архива нет. Сначала загрузите его через scp." >&2
  exit 1
fi

if [ ! -d "$SITE" ]; then
  echo "ОШИБКА: каталога сайта нет: $SITE" >&2
  exit 1
fi

if [ ! -f "$SITE/.env" ]; then
  echo "ОШИБКА: на сервере нет .env. Без него приложение не запустится." >&2
  exit 1
fi

# --- 1. Что внутри -------------------------------------------------------
echo
echo "== Содержимое архива =="
python - "$ZIP" <<'PY'
import sys
import zipfile

with zipfile.ZipFile(sys.argv[1]) as zf:
    names = zf.namelist()
    bad = zf.testzip()

if bad:
    raise SystemExit(f"ОШИБКА: повреждён файл {bad}")

need = {"index.html", "my.html", "my.js", "app/main.py", "app/db.py", "app/mail.py"}
missing = sorted(need - set(names))
if missing:
    raise SystemExit("ОШИБКА: в архиве нет: " + ", ".join(missing))

print(f"файлов: {len(names)}, архив цел")
for name in ("my.html", "my.js", "app/mail.py"):
    print(f"  есть {name}")
PY

# --- 2. Копия базы -------------------------------------------------------
# Путь берём из .env: на боевом сайте база лежит вне веб-корня,
# иначе её можно скачать по адресу /data/app.db.
STAMP="$(date +%Y%m%d-%H%M%S)"
DB="$(grep -E '^DB_PATH=' "$SITE/.env" | tail -1 | cut -d= -f2-)"
if [ -z "$DB" ]; then
  DB="$SITE/data/app.db"
fi
case "$DB" in
  /*) ;;
  *) DB="$SITE/$DB" ;;
esac

if [ -f "$DB" ]; then
  cp "$DB" "$DB.bak-$STAMP"
  echo
  echo "Копия базы: $DB.bak-$STAMP"
fi

# --- 3. Распаковка -------------------------------------------------------
echo
echo "== Распаковка =="
# -o перезаписывает файлы; .env и venv в архиве отсутствуют,
# поэтому настройки и окружение остаются как были.
python -m zipfile -e "$ZIP" "$SITE"
echo "готово"

# --- 3b. Служебные файлы — вне веб-корня ---------------------------------
# DEPLOY.md, requirements.txt и tools/ нужны при установке, но на сайте
# они лишние: nginx отдаёт их как обычные файлы. Переносим в домашний
# каталог, чтобы по адресу сайта они не открывались.
SETUP="$HOME/velobike-setup"
mkdir -p "$SETUP"
for item in DEPLOY.md requirements.txt .env.example tools; do
  if [ -e "$SITE/$item" ]; then
    rm -rf "$SETUP/$item"
    mv "$SITE/$item" "$SETUP/$item"
  fi
done
# Мусор прежних установок: CGI-каталог и копия .env.
rm -rf "$SITE/cgi-bin" "$SITE/.env.save" "$SITE/.env.before-cabinet"
echo "служебные файлы в $SETUP"

# --- 3c. Данные не должны лежать в веб-корне ----------------------------
# nginx отдаёт любой файл из каталога сайта. База заявок и письма с кодами
# входа по адресу /data/app.db скачиваются любым желающим.
if [ -e "$SITE/data/app.db" ] || [ -e "$SITE/data/mail" ]; then
  echo
  echo "ВНИМАНИЕ: данные лежат в веб-корне ($SITE/data)."
  echo "Их можно скачать по адресу сайта. Вынесите их и поправьте .env:"
  echo "  mkdir -p $HOME/velobike-runtime"
  echo "  mv $SITE/data/app.db $HOME/velobike-runtime/app.db"
  echo "  mv $SITE/data/mail   $HOME/velobike-runtime/mail"
  echo "  DB_PATH=$HOME/velobike-runtime/app.db"
  echo "  MAIL_DIR=$HOME/velobike-runtime/mail"
fi

# --- 4. Очистка заявок ---------------------------------------------------
if [ "$CLEAN" = "1" ]; then
  echo
  echo "== Очистка заявок =="
  ( cd "$SITE" && python - <<'PY'
from app import db

with db.connect() as conn:
    for table in ("classify_log", "requests", "client_sessions", "login_codes", "clients", "usage"):
        conn.execute(f"DELETE FROM {table}")
    print("таблицы очищены")

with db.connect() as conn:
    for table in ("requests", "clients", "login_codes", "client_sessions"):
        left = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(f"  {table}: {left}")
PY
  )
fi

# --- 5. Перезапуск и проверка -------------------------------------------
echo
echo "== Перезапуск =="
# .restart-app на этом хостинге не действует. Штатный способ для Passenger —
# tmp/restart.txt: он поднимает новый процесс приложения.
mkdir -p "$SITE/tmp"
touch "$SITE/tmp/restart.txt"
rm -f "$SITE/.restart-app"
sleep 12

echo
echo "== Проверка =="
for path in / /admin /my /my.js /api/status; do
  code="$(curl -s -o /dev/null -w '%{http_code}' "https://xn--80aeamwjrexmd4d.xn--p1ai$path")"
  printf '  %-14s %s\n' "$path" "$code"
done

# Эти адреса должны быть закрыты: 404 или 403.
echo "  --- закрытость данных и служебных файлов ---"
for path in /data/ /data/app.db /data/mail/ /DEPLOY.md /requirements.txt /.env; do
  code="$(curl -s -o /dev/null -w '%{http_code}' "https://xn--80aeamwjrexmd4d.xn--p1ai$path")"
  case "$code" in
    404|403) verdict="ок" ;;
    *) verdict="ПРОВЕРЬТЕ" ;;
  esac
  printf '  %-20s %s %s\n' "$path" "$code" "$verdict"
done

echo
echo "Готово. Откройте https://ушаковсветло.рф/my и проверьте вход по коду."
