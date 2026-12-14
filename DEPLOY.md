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
| Домен кириллический | Каталог сайта: `xn--80aeamwjrexmd4d.xn--p1ai` — подтверждено в панели |
| SQLite — файл на диске | Каталог `data/` должен быть доступен на запись |
| SSL уже выпущен | В панели стоит отметка SSL, значит `COOKIE_SECURE=1` можно ставить сразу |
| Passenger не посылает ASGI-событие запуска | `db.init_db()` вызывается прямо в `passenger_wsgi.py` |
| Python-хостинг не работает с автоподдоменами | Используйте основной домен или поддомен как отдельный сайт |

---

## Шаг 1. Включить Python в панели

Изначально сайт работал на **PHP FastCGI (Apache) 8.4.28** — этот обработчик
не умеет запускать Python.

Что сделано в панели (ispmanager → Сайты → `ушаковсветло.рф` → **Изменить**,
блок **Дополнительные возможности**):

| Параметр | Значение |
|---|---|
| Автоподдомены | отключено |
| PHP | снят |
| CGI-скрипты | включены |
| Обратный прокси | снят |
| Python | включён |
| Версия Python | **python-3.14** |
| Заблокировать доступ ИИ ботам | включено |

После этого нажать **Сохранить**. В списке сайтов в колонке
«Обработчик» должно появиться **Python** вместо `PHP FastCGI (Apache)`.

Про блокировку ИИ-ботов: она закрывает входящие запросы от GPTBot,
ChatGPT-User и подобных. Наш сервис обращается к модели исходящим
запросом, поэтому при `LLM_MODE=live` эта настройка не мешает.

Запомните **логин услуги хостинга** — `u3761840`. Он нужен в путях.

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

Версия в панели — **python-3.14**, значит в пути будет каталог вида
`python-3.14.0` или `python-3.14.2`. Первая команда показывает точное имя:
подставьте его.

Домашний каталог `~` на Reg.ru — это `/var/www/u3761840/data`, поэтому
venv окажется в `/var/www/u3761840/data/velobikeenv`. `passenger_wsgi.py`
ищет окружение именно там, так что путь вручную вписывать не нужно.

---

## Шаг 3. Загрузить файлы

Корень сайта: `/var/www/u3761840/data/www/xn--80aeamwjrexmd4d.xn--p1ai/`
(в панели он показан как `/www/xn--80aeamwjrexmd4d…`).

Каталог домена уточните:

```bash
ls ~/www
cd ~/www/xn--80aeamwjrexmd4d.xn--p1ai
pwd
```

**Важно:** перед первой загрузкой удалите из каталога сайта всё, что там есть
(заглушки хостинга). Иначе Passenger может отдать чужой `index.html`.

Загрузите содержимое архива `velobike-deploy-<sha>.zip` в корень сайта.
Удобнее всего через SFTP (FileZilla, WinSCP) или распаковав архив на сервере:

```bash
cd ~/www/xn--80aeamwjrexmd4d.xn--p1ai
unzip -o ~/velobike-deploy.zip
```

Должно получиться так:

```
xn--80aeamwjrexmd4d.xn--p1ai/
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
cd ~/www/xn--80aeamwjrexmd4d.xn--p1ai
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
cd ~/www/xn--80aeamwjrexmd4d.xn--p1ai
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

- `COOKIE_SECURE=1` — сертификат у сайта уже есть, поэтому ставим сразу.
  Если временно откроете сайт по `http`, браузер не пришлёт куку и вход
  в `/admin` не сработает: тогда поставьте `0` и верните `1` после HTTPS.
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
cd ~/www/xn--80aeamwjrexmd4d.xn--p1ai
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
cd ~/www/xn--80aeamwjrexmd4d.xn--p1ai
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

Сертификат уже выпущен: в панели у сайта стоит отметка **SSL**.
Поэтому отдельно выпускать ничего не нужно — проверьте только, что
сайт открывается по `https://`, и что `.env` содержит `COOKIE_SECURE=1`.

1. Откройте `https://xn--80aeamwjrexmd4d.xn--p1ai/` — должен быть замок.
2. Если открывается и по `http://`, включите перенаправление на HTTPS
   в настройках сайта в панели.
3. Перезапустите приложение: `touch .restart-app`.

Проверка: `curl -I https://xn--80aeamwjrexmd4d.xn--p1ai/` → `200`.

Если сертификат вдруг не действует (просрочен, выписан на другое имя) —
раздел **SSL-сертификаты** в панели, выпустите Let's Encrypt заново.

---

## Обновление проекта

```bash
cd ~/www/xn--80aeamwjrexmd4d.xn--p1ai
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
