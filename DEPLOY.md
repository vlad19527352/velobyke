# Развёртывание на Reg.ru (виртуальный хостинг)

Проект: сервис заявок «Велобайк».
Домен: **ушаковсветло.рф** → punycode `xn--80aeamwjrexmd4d.xn--p1ai`.
Хостинг: виртуальный, панель **ispmanager**, Python через **Passenger**.

---

## Что важно знать до начала

| Обстоятельство | Следствие |
|---|---|
| Passenger умеет только WSGI, FastAPI — ASGI | Мост `a2wsgi` в `passenger_wsgi.py` |
| Панель даёт Python до 3.14 | Версия в панели, venv и `PY_VERSION` в `passenger_wsgi.py` должны совпадать |
| Домен кириллический | Каталог сайта может называться `xn--80aeamwjrexmd4d.xn--p1ai`; уточните `ls ~/www` |
| SQLite — файл на диске | Каталог `data/` должен быть доступен на запись |
| Passenger не посылает ASGI-событие запуска | `db.init_db()` вызывается прямо в `passenger_wsgi.py` |
| Python-хостинг не работает с автоподдоменами | Используйте основной домен или поддомен как отдельный сайт |

---

## Шаг 1. Включить Python в панели

1. Войдите в панель управления хостингом.
2. **Сайты** → выберите домен → **Изменить**.
3. В разделе **Дополнительные возможности** включите **CGI-скрипты** и **Python**.
4. Выберите версию Python — **3.14** (или максимальную доступную).
5. Нажмите **ОК**.

Запомните **логин услуги хостинга** — он вида `u3761840`. Он нужен в путях.

---

## Шаг 2. Создать виртуальное окружение (SSH)

Подключитесь по SSH и выполните:

```bash
cd ~
ls -la /opt/python/*/bin/python          # какие версии доступны
/opt/python/python-3.14.0/bin/python -m venv velobikeenv
source velobikeenv/bin/activate
pip install --upgrade pip
```

Путь к интерпретатору подставьте тот, который реально есть в `/opt/python/`.
Имя `velobikeenv` менять можно — тогда поменяйте и `VENV` в `passenger_wsgi.py`.

---

## Шаг 3. Загрузить файлы

Корень сайта: `/var/www/u3761840/data/www/<каталог домена>/`.

Каталог домена уточните:

```bash
ls ~/www
cd ~/www/<каталог домена>
pwd
```

**Важно:** перед первой загрузкой удалите из каталога сайта всё, что там есть
(заглушки хостинга). Иначе Passenger может отдать чужой `index.html`.

Загрузите содержимое архива `velobike-deploy-<sha>.zip` в корень сайта.
Удобнее всего через SFTP (FileZilla, WinSCP) или распаковав архив на сервере:

```bash
cd ~/www/<каталог домена>
unzip -o ~/velobike-deploy.zip
```

Должно получиться так:

```
<каталог домена>/
├── app/
├── photos/
├── index.html
├── admin.html
├── script.js
├── styles.css
├── admin.js
├── admin.css
├── passenger_wsgi.py
├── requirements.txt
├── .env               ← создаётся на сервере, в архив не входит
└── data/              ← создаётся автоматически, должна быть записываемой
```

`tests/`, `README.md`, `REPORT.md`, `requirements-dev.txt`, `run.bat`
на хостинг можно не загружать — они не нужны для работы.

---

## Шаг 4. Установить зависимости

```bash
source ~/velobikeenv/bin/activate
cd ~/www/<каталог домена>
pip install -r requirements.txt
```

Ставятся только `fastapi` и `a2wsgi`. `uvicorn` на Passenger не нужен.

Проверьте импорт:

```bash
python -c "import fastapi, a2wsgi; print(fastapi.__version__, a2wsgi.__version__)"
```

---

## Шаг 5. Создать `.env` на сервере

```bash
cd ~/www/<каталог домена>
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Скопируйте вывод и создайте файл:

```bash
nano .env
```

Содержимое (подставьте свой секрет и пароль):

```
ADMIN_PASSWORD=ваш-пароль-для-админки
SESSION_SECRET=вывод-команды-выше
SESSION_HOURS=12
COOKIE_SECURE=1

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
```

Пояснения:

- `COOKIE_SECURE=1` — только после подключения HTTPS. На `http` браузер
  не пришлёт куку, и вход в `/admin` не сработает.
- `LLM_MODE=demo` — сайт работает без модели и без ключа. Переключите на `live`,
  когда появится ключ провайдера.
- `DB_PATH` — относительный путь, считается от корня проекта.

Права на файл:

```bash
chmod 600 .env
```

---

## Шаг 6. Проверить окружение

В `passenger_wsgi.py` логин уже подставлен: `LOGIN = "u3761840"`.
Имя venv и версию Python вписывать не нужно — файл находит их сам.

Запустите самопроверку из каталога сайта:

```bash
source ~/velobikeenv/bin/activate
cd ~/www/<каталог домена>
python tools/server_check.py
```

Скрипт ничего не меняет. Он покажет версию Python, наличие `fastapi`
и `a2wsgi`, файлы проекта, состояние `.env`, права на `data/`
и готовые значения для `passenger_wsgi.py`.

Если автопоиск не сработал (в выводе будет «окружение не найдено»),
впишите вручную:

```python
LOGIN = "u3761840"
VENV = "velobikeenv"      # имя вашего venv
PY_VERSION = "3.14"       # версия из панели
```

Проверить пути:

```bash
ls /var/www/u3761840/data/velobikeenv/bin/python
ls /var/www/u3761840/data/velobikeenv/lib/python3.14/site-packages
```

---

## Шаг 7. Права на данные и перезапуск

```bash
cd ~/www/<каталог домена>
mkdir -p data
chmod 755 data
touch .restart-app
```

Passenger перезапустит приложение и удалит `.restart-app` сам.
Первый запрос создаст `data/app.db`.

---

## Шаг 8. Проверить

Откройте по очереди:

| Адрес | Ожидание |
|---|---|
| `https://ушаковсветло.рф/` | Страница с формой, фото, цены |
| `https://ушаковсветло.рф/api/status` | JSON, `"mode":"demo"`, `"admin_ready":true` |
| `https://ушаковсветло.рф/admin` | Форма входа |
| вход с `ADMIN_PASSWORD` | Список заявок |
| отправка заявки с сайта | Появляется в `/admin` |

Если `admin_ready: false` — не задан `ADMIN_PASSWORD` или `SESSION_SECRET`.

---

## Шаг 9. HTTPS и домен

1. В панели включите **бесплатный SSL-сертификат** (Let's Encrypt) для домена.
2. Дождитесь выпуска, проверьте `https://`.
3. Убедитесь, что `.env` содержит `COOKIE_SECURE=1`, и перезапустите:
   `touch .restart-app`.
4. Включите перенаправление с `http` на `https` в панели.

Проверка: `curl -I https://xn--80aeamwjrexmd4d.xn--p1ai/` → `200`.

---

## Обновление проекта

```bash
cd ~/www/<каталог домена>
# заменить изменённые файлы
source ~/velobikeenv/bin/activate
pip install -r requirements.txt   # если менялись зависимости
touch .restart-app
```

`.env` и `data/` при обновлении не трогайте.

---

## Диагностика

| Симптом | Что смотреть |
|---|---|
| 500 на всех страницах | `~/logs/` — лог ошибок сайта; чаще всего неверный `INTERP` или `SITE_PACKAGES` |
| `ModuleNotFoundError: fastapi` | Passenger запустил системный Python: проверьте путь в `INTERP` |
| `admin_ready: false` | `.env` не читается: проверьте путь, кодировку UTF-8, права `600` |
| Вход не срабатывает | `COOKIE_SECURE=1` без HTTPS |
| `unable to open database file` | нет прав на `data/` |
| Изменения не видны | не создан `.restart-app` |
| 502/503 | Passenger не смог стартовать приложение: смотрите лог сайта |

Логи на Reg.ru обычно лежат в `~/logs/<домен>-error.log` или доступны
в панели в разделе «Логи».

---

## Ограничения этой конфигурации

Проверено локально через эмуляцию WSGI, но **не проверено на живом хостинге**:

- поведение Passenger с `a2wsgi` под нагрузкой;
- одновременная запись в SQLite при нескольких процессах Passenger;
- фактическая версия Python 3.14 и наличие колёс пакетов.

До публикации остаётся закрыть:

1. **Перебор пароля.** `POST /api/login` не ограничен. Нужен троттлинг
   (например, счётчик неудач по IP в таблице).
2. **Спам в заявках.** `POST /api/requests` не ограничен: `DAILY_LIMIT`
   считает только обращения к модели. Нужен лимит по IP или капча.
3. **Открытая документация.** `/api/docs` доступна публично. Закрыть
   или отключить в проде.
4. **Персональные данные.** Собираются имя, телефон, почта. Нужны политика
   обработки ПДн и уведомление РКН.
5. **Передача текста заявки внешней модели.** При `LLM_MODE=live` текст уходит
   провайдеру. Нужно согласовать с политикой ПДн.

---

## Чеклист загрузки

- [ ] Python 3.14 включён в панели для домена
- [ ] venv создан, `fastapi` и `a2wsgi` установлены
- [ ] каталог сайта очищен от заглушек
- [ ] файлы проекта загружены
- [ ] `.env` создан, `chmod 600`
- [ ] `python tools/server_check.py` не показывает ошибок
- [ ] `data/` существует и доступна на запись
- [ ] `.restart-app` создан
- [ ] `/` и `/api/status` отвечают 200
- [ ] вход в `/admin` работает
- [ ] заявка с сайта появляется в списке
- [ ] SSL выпущен, `COOKIE_SECURE=1`, редирект на HTTPS
