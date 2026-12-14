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

Подключитесь по SSH. Проверено на сервере 14.12.2026:

| Что | Значение |
|---|---|
| Домашний каталог | `/var/www/u3761840/data` |
| Интерпретатор | `/opt/python/python-3.14/bin/python` |

```bash
cd ~
/opt/python/python-3.14/bin/python -V
/opt/python/python-3.14/bin/python -m venv velobikeenv
source ~/velobikeenv/bin/activate
python -V
which python
pip install --upgrade pip
```

`which python` должен показать
`/var/www/u3761840/data/velobikeenv/bin/python`. `passenger_wsgi.py`
ищет окружение именно там, поэтому путь вручную вписывать не нужно.

---

## Шаг 3. Загрузить файлы

Корень сайта: `/var/www/u3761840/data/www/xn--80aeamwjrexmd4d.xn--p1ai/`
(в панели он показан как `/www/xn--80aeamwjrexmd4d…`).

В `~/www` два имени, и это не дубликаты:

```
drwxr-xr-x  xn--80aeamwjrexmd4d.xn--p1ai      ← настоящий каталог сайта
lrwxrwxrwx  ушаковсветло.рф -> xn--80aeamwjrexmd4d.xn--p1ai
```

`ушаковсветло.рф` — симлинк, принадлежит `root`. **Не удаляйте его**:
он связывает кириллическое имя домена с рабочим каталогом. Работаем
в `xn--80aeamwjrexmd4d.xn--p1ai`.

Сейчас внутри только заглушка хостинга:

```
cgi-bin/          каталог CGI
index.html        768 КБ — страница-заглушка Reg.ru
```

**Важно:** перед первой загрузкой удалите заглушку хостинга, иначе
Passenger может отдать чужой `index.html`.

Самый короткий путь — `scp` из PowerShell на вашем компьютере (OpenSSH
в Windows уже есть):

```powershell
scp "C:\Users\v7910\курс2026VC\finish26\dist\velobike-deploy.zip" u3761840@server25.hosting.reg.ru:~/www/xn--80aeamwjrexmd4d.xn--p1ai/
```

Альтернатива — SFTP (WinSCP, FileZilla) или «Менеджер файлов» в панели.

Затем на сервере:

```bash
cd ~/www/xn--80aeamwjrexmd4d.xn--p1ai
rm -f index.html
rm -rf cgi-bin
unzip -o velobike-deploy.zip
rm -f velobike-deploy.zip
ls
```

Если `unzip` не установлен (`unzip: command not found`), распакуйте
встроенным модулем Python:

```bash
/opt/python/python-3.14/bin/python -m zipfile -e velobike-deploy.zip .
rm -f velobike-deploy.zip
ls -a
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
├── tools/
│   ├── server_check.py
│   └── bootstrap.sh
├── .env               ← создаётся на сервере, в архив не входит
└── data/              ← создаётся автоматически, должна быть записываемой
```

`tests/`, `README.md`, `REPORT.md`, `requirements-dev.txt`, `run.bat`
на хостинг можно не загружать — они не нужны для работы.

---

## Шаг 4. Установить зависимости

Есть два пути: вручную (шаги 4–7) или одним скриптом.

### Быстрый путь: один скрипт

После того как файлы загружены и распакованы, выполните **одну команду**:

```bash
cd ~/www/xn--80aeamwjrexmd4d.xn--p1ai && bash tools/bootstrap.sh
```

Скрипт делает всё сразу:

1. проверяет каталог и интерпретатор `/opt/python/python-3.14/bin/python`;
2. создаёт venv `~/velobikeenv` (если его ещё нет);
3. обновляет pip и ставит `fastapi` + `a2wsgi`;
4. проверяет импорт и печатает версии;
5. создаёт `data/` и проверяет запись;
6. создаёт `.env` со случайным паролем и секретом, права `600`;
7. запускает `tools/server_check.py`;
8. печатает пароль для `/admin` — **запишите его**.

Повторный запуск безопасен: существующие venv и `.env` он не трогает.

Если зависимость не установилась, скрипт остановится с подсказкой
про Python 3.12.

### Вручную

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

## Шаг 9. HTTPS и редирект

**Let's Encrypt выпущен 14.12.2026** и привязан к сайту: в панели это
сертификат `ушаковсветло.рф_le3`, отмечен как используемый.

```
issuer  = C=US, O=Let's Encrypt, CN=YR1
notAfter= Mar 14 16:55:41 2027 GMT
SAN     = www.xn--80aeamwjrexmd4d.xn--p1ai, xn--80aeamwjrexmd4d.xn--p1ai
```

Сертификат покрывает оба имени и проходит строгую проверку цепочки.
Самоподписанный `ушаковсветло.рф` остался в списке, но не привязан —
удалять его не обязательно.

### Редирект на HTTPS: две точки, а не одна

**Важно понимать архитектуру.** nginx на Reg.ru отдаёт статику сам,
не передавая запрос приложению. Видно по заголовкам:

| Путь | ETag | Кто отдаёт |
|---|---|---|
| `/` | есть | **nginx** |
| `/styles.css` | есть | **nginx** |
| `/api/status` | нет | приложение |

Поэтому редирект сделан в двух местах:

1. **Страницы** — скрипт в `<head>` файлов `index.html` и `admin.html`.
   Срабатывает до отрисовки, домен берёт из `location.host`.
2. **API** — middleware в `app/main.py`, отвечает `301` при
   `X-Forwarded-Proto: http`.

Включается в `.env`:

```
FORCE_HTTPS=1
```

Для страниц эта настройка не нужна — скрипт работает всегда, потому что
проверяет `location.protocol` в браузере. `FORCE_HTTPS` управляет только
серверным редиректом для API.

Проверка API:

```bash
curl -s -o /dev/null -w "%{http_code} -> %{redirect_url}\n" \
  -H "X-Forwarded-Proto: http" http://xn--80aeamwjrexmd4d.xn--p1ai/api/status
```

Ожидается `301 -> https://.../api/status`.

Проверка страницы — наличие скрипта в отдаваемом HTML:

```bash
curl -s -A "Mozilla/5.0" http://xn--80aeamwjrexmd4d.xn--p1ai/ | grep -c "location.protocol"
```

Ожидается `1`.

**Ограничение:** сама HTML-страница приходит по HTTP, и только потом
браузер переходит на HTTPS. Полноценный `301` для статики возможен лишь
правкой конфига nginx. Для учебного проекта принят вариант со скриптом;
для боевого нужен доступ к конфигурации веб-сервера.

### Почему curl без браузерного UA видит другое

WAF Reg.ru отдаёт заглушку скриптам без `User-Agent` браузера.
Поэтому `curl` без `-A` на `/admin` вернёт 138 байт вместо страницы.
Добавляйте `-A "Mozilla/5.0"` и сохраняйте куки через `-c`/`-b`.

### Если понадобится выпустить заново

1. Панель → **SSL-сертификаты** → **Добавить сертификат** → **Let's Encrypt**.
2. Отметьте **оба** имени: `xn--80aeamwjrexmd4d.xn--p1ai` и
   `www.xn--80aeamwjrexmd4d.xn--p1ai`. Без `www` сертификат не покроет
   основной адрес: браузеры смотрят только `SAN`, а не `CN`.
3. Подтверждение идёт по HTTP, файл кладётся в `.well-known/acme-challenge/`.
   nginx отдаёт его раньше Passenger, приложение проверку не ломает.
4. После выпуска — **привязать к сайту**.

### Проверка сертификата

```bash
cd ~/www/xn--80aeamwjrexmd4d.xn--p1ai && /opt/python/python-3.14/bin/python -c "
import ssl, socket
for h in ['xn--80aeamwjrexmd4d.xn--p1ai','www.xn--80aeamwjrexmd4d.xn--p1ai']:
    ctx = ssl.create_default_context()
    with socket.create_connection((h,443),timeout=10) as s:
        with ctx.wrap_socket(s, server_hostname=h) as ss:
            print(h, '-> CA пройден,', ss.version())
"
```

Две строки без исключения — сертификат доверенный и покрывает оба имени.

### Автопродление

Let's Encrypt действует 90 дней. ispmanager продлевает его сам, если
в настройках сертификата включено автопродление. Проверьте это заранее:
просроченный сертификат даст ту же ошибку «Подключение не защищено».
Дата истечения текущего — **14.03.2027**.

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
| `client_loop: send disconnect` | обрыв SSH, см. ниже |
| `Connection closed by ... port 22` | не принят пароль SSH, см. ниже |

### WAF Reg.ru и адрес `/admin`

nginx на стороне хостинга защищает от сканеров: запрос на URL со словом
`admin` получает страницу-заглушку с `meta refresh` на `/admin?attempt=1`,
затем `attempt=2` и так далее. В заголовках ответа видно куку `RCPC`.

Это не ошибка приложения. В браузере первый заход даёт мгновенную
перезагрузку, после которой админка открывается нормально.

Для `curl` нужен прогрев — два запроса с сохранением кук:

```bash
curl -s -c /tmp/c.txt -b /tmp/c.txt https://xn--80aeamwjrexmd4d.xn--p1ai/admin > /dev/null
curl -s -c /tmp/c.txt -b /tmp/c.txt https://xn--80aeamwjrexmd4d.xn--p1ai/admin | head -3
```

API под фильтр не попадает: `/api/status`, `/api/login`, `/api/requests`
отвечают сразу.

### SSH не пускает: Connection closed by ... port 22

Сервер принял соединение, запросил пароль и закрыл его сразу после ввода.
Порт при этом открыт, сайт работает — значит дело в аутентификации,
а не в блокировке.

Проверка по порядку:

1. **Пароль.** Для SSH нужен пароль **услуги хостинга** (`u3761840`),
   а не обязательно тот, которым вы входите в панель. Посмотрите
   в панели раздел с пользователями услуги или письмо о заказе хостинга.

2. **Сменить пароль.** В ispmanager откройте раздел с пользователями
   услуги (или «FTP-пользователи») → пользователь `u3761840` → сменить
   пароль. Новый пароль действует и для SSH, и для FTP. Подождите
   минуту и пробуйте снова.

3. **Подробный вывод.** Запустите с диагностикой:

```powershell
ssh -v u3761840@server25.hosting.reg.ru
```

В логе видно этап: `Authentications that can continue: password` —
сервер ждёт пароль; `Permission denied` — пароль неверный;
`Connection closed` без `Permission denied` — чаще всего тоже пароль.

4. **SSH выключен для услуги.** В панели проверьте, что доступ по SSH
   разрешён. На некоторых тарифах его включают отдельно или он доступен
   только с разрешённых адресов.

Если SSH недоступен совсем, venv создать негде: `python -m venv` требует
командной строки. Тогда варианты — включить SSH через поддержку Reg.ru
либо перейти на VPS.

### Обрыв SSH

Если соединение падает с `Connection reset` или `send disconnect`,
приглашение возвращается к `PS C:\Users\...` — вы снова на своём компьютере,
и команды Linux выполняются уже локально.

Что делать:

1. Переподключиться и включить keepalive:

```powershell
ssh -o ServerAliveInterval=30 u3761840@server25.hosting.reg.ru
```

2. Внутри сессии запустить `screen`, чтобы работа пережила обрыв:

```bash
which screen tmux
screen -S velo
```

Отсоединиться от screen — `Ctrl+A`, затем `D`. Вернуться — `screen -r velo`.

3. Длинные шаги выполнять одной строкой через `&&`, чтобы успеть
   до обрыва.

Проверка, что вы на сервере, а не в Windows:

```bash
uname -a
```

Если ответ содержит `Linux` — вы на сервере. Если ошибка PowerShell —
значит команда ушла локально.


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
