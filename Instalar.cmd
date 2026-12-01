@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\instalar.ps1"
if errorlevel 1 (
  echo.
  echo A instalacao nao foi concluida. Veja a mensagem acima.
)
pause
