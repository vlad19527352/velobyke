@echo off
set "YB=%ProgramFiles(x86)%\Yandex\YandexBrowser\Application\browser.exe"
echo YB=%YB%
if exist "%YB%" (echo RESULT: FOUND) else (echo RESULT: NOT_FOUND)
