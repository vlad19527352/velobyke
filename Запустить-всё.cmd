@echo off
chcp 65001 >nul
rem ==========================================================================
rem  Велобайк - запуск всего проекта одной командой.
rem  Поднимает два сервера в отдельных окнах и открывает браузер:
rem    1) сайт мастерской   http://127.0.0.1:8000
rem    2) клиентский портал http://127.0.0.1:8775
rem  Остановка: закройте окна серверов или нажмите Ctrl+C в каждом.
rem ==========================================================================
cd /d "%~dp0"

echo ==========================================================
echo  Велобайк - запуск сайта и клиентского портала
echo ==========================================================
echo.

where python >nul 2>&1
if errorlevel 1 (echo [ОШИБКА] Python не найден в PATH. Установите Python 3.10+ и повторите. & pause & exit /b 1)

if not exist "app\main.py" (echo [ОШИБКА] Не найдена папка app с сайтом мастерской. & echo Положите файл в корень проекта рядом с run.bat. & pause & exit /b 1)
if not exist "ZerocoderClient\start\server.py" (echo [ОШИБКА] Не найден ZerocoderClient\start\server.py. & pause & exit /b 1)

rem --- Сайт мастерской: запускаем, только если порт 8000 свободен ----------
python -c "import socket,sys;s=socket.socket();s.settimeout(1);sys.exit(0 if s.connect_ex(('127.0.0.1',8000))==0 else 1)" >nul 2>&1
if errorlevel 1 (start "Велобайк - сайт (8000)" cmd /k "python -m uvicorn app.main:app --host 127.0.0.1 --port 8000")
if errorlevel 1 (echo Запускаю сайт мастерской на http://127.0.0.1:8000 ...)
if not errorlevel 1 (echo Сайт мастерской уже работает: http://127.0.0.1:8000)

rem --- Клиентский портал: запускаем, только если порт 8775 свободен --------
python -c "import socket,sys;s=socket.socket();s.settimeout(1);sys.exit(0 if s.connect_ex(('127.0.0.1',8775))==0 else 1)" >nul 2>&1
if errorlevel 1 (start "Велобайк - портал (8775)" /D "%~dp0ZerocoderClient\start" cmd /k "python server.py")
if errorlevel 1 (echo Запускаю клиентский портал на http://127.0.0.1:8775 ...)
if not errorlevel 1 (echo Клиентский портал уже работает: http://127.0.0.1:8775)

echo.
echo Жду, пока серверы ответят ...
%SystemRoot%\System32\timeout.exe /t 6 /nobreak >nul

python -c "import socket,sys;s=socket.socket();s.settimeout(1);sys.exit(0 if s.connect_ex(('127.0.0.1',8000))==0 else 1)" >nul 2>&1
if errorlevel 1 (echo [ВНИМАНИЕ] Сайт пока не ответил. Загляните в его окно.) else (echo Сайт мастерской готов: http://127.0.0.1:8000)

python -c "import socket,sys;s=socket.socket();s.settimeout(1);sys.exit(0 if s.connect_ex(('127.0.0.1',8775))==0 else 1)" >nul 2>&1
if errorlevel 1 (echo [ВНИМАНИЕ] Портал пока не ответил. Загляните в его окно.) else (echo Клиентский портал готов: http://127.0.0.1:8775)

echo.
echo ==========================================================
echo  Адреса:
echo    Сайт мастерской   http://127.0.0.1:8000
echo    Клиентский портал http://127.0.0.1:8775
echo    Окно оператора    http://127.0.0.1:8775/operator
echo.
echo  Логины портала: client-a, client-b, operator
echo  Пароль - тот, что вы задали при первом запуске портала.
echo.
echo  Остановка: закройте окна серверов или Ctrl+C в каждом.
echo ==========================================================
echo.

rem --- Открытие в браузере: Яндекс Браузер, если найден, иначе по умолчанию ---
set "YB=%ProgramFiles(x86)%\Yandex\YandexBrowser\Application\browser.exe"
if not exist "%YB%" set "YB=%ProgramFiles%\Yandex\YandexBrowser\Application\browser.exe"
if not exist "%YB%" set "YB=%LOCALAPPDATA%\Yandex\YandexBrowser\Application\browser.exe"

if exist "%YB%" (
  echo Открываю в Яндекс Браузере.
  start "" "%YB%" "http://127.0.0.1:8000/"
  start "" "%YB%" "http://127.0.0.1:8775/"
) else (
  echo Яндекс Браузер не найден - открываю в браузере по умолчанию.
  start "" "http://127.0.0.1:8000/"
  start "" "http://127.0.0.1:8775/"
)

echo Это окно можно закрыть: серверы работают в своих окнах.
%SystemRoot%\System32\timeout.exe /t 8 /nobreak >nul
exit /b 0
