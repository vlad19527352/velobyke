p = "Запустить-всё.cmd"
text = open(p, "rb").read().decode("utf-8")

old = 'start "" "http://127.0.0.1:8000/"\r\nstart "" "http://127.0.0.1:8775/"'
new = (
    'rem --- Открытие в браузере: Яндекс Браузер, если найден, иначе по умолчанию ---\r\n'
    'set "YB=%ProgramFiles(x86)%\\Yandex\\YandexBrowser\\Application\\browser.exe"\r\n'
    'if not exist "%YB%" set "YB=%ProgramFiles%\\Yandex\\YandexBrowser\\Application\\browser.exe"\r\n'
    'if not exist "%YB%" set "YB=%LOCALAPPDATA%\\Yandex\\YandexBrowser\\Application\\browser.exe"\r\n'
    '\r\n'
    'if exist "%YB%" (\r\n'
    '  echo Открываю в Яндекс Браузере.\r\n'
    '  start "" "%YB%" "http://127.0.0.1:8000/"\r\n'
    '  start "" "%YB%" "http://127.0.0.1:8775/"\r\n'
    ') else (\r\n'
    '  echo Яндекс Браузер не найден - открываю в браузере по умолчанию.\r\n'
    '  start "" "http://127.0.0.1:8000/"\r\n'
    '  start "" "http://127.0.0.1:8775/"\r\n'
    ')'
)

if old not in text:
    print("ОШИБКА: шаблон не найден")
else:
    text = text.replace(old, new)
    open(p, "wb").write(text.encode("utf-8"))
    print("готово")

b = open(p, "rb").read()
print("CRLF:", b.count(b"\r\n"), "| одиночных LF:", b.count(b"\n") - b.count(b"\r\n"))
