@echo off
rem Gera o programa em dist\ConvertePedido\ (o GitHub usa este mesmo arquivo para publicar as versoes).
cd /d "%~dp0"
.venv\Scripts\python -m PyInstaller --noconfirm --clean --windowed --onedir ^
  --name ConvertePedido ^
  --collect-data customtkinter ^
  --exclude-module pytest ^
  app.py
if errorlevel 1 exit /b 1
copy /y config.json dist\ConvertePedido\ >nul
copy /y LEIA-ME.txt dist\ConvertePedido\ >nul
rem clientes.txt tem dados de clientes: fora do GitHub; so entra no build feito neste computador
if exist clientes.txt copy /y clientes.txt dist\ConvertePedido\ >nul
echo.
echo Pronto: dist\ConvertePedido\ConvertePedido.exe
exit /b 0
