@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
where py >nul 2>nul
if errorlevel 1 goto python
py -3 "%~dp0tools\flash_spectradeck.py" %*
goto finish
:python
python "%~dp0tools\flash_spectradeck.py" %*
:finish
set "FLASH_RESULT=%ERRORLEVEL%"
if "%~1"=="" pause
exit /b %FLASH_RESULT%
