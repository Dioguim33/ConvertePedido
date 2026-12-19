@echo off
rem Gera o programa em dist\DeParaPedidos\ (o GitHub usa este mesmo arquivo para publicar as versoes).
cd /d "%~dp0"
.venv\Scripts\python -m PyInstaller --noconfirm --clean --windowed --onedir ^
  --name DeParaPedidos ^
  --collect-data customtkinter ^
  --exclude-module pytest ^
  app.py
if errorlevel 1 exit /b 1
copy /y config.json dist\DeParaPedidos\ >nul
copy /y LEIA-ME.txt dist\DeParaPedidos\ >nul
rem clientes.txt tem dados de clientes: fora do GitHub; so entra no build feito neste computador
if exist clientes.txt copy /y clientes.txt dist\DeParaPedidos\ >nul
echo.
echo Pronto: dist\DeParaPedidos\DeParaPedidos.exe
exit /b 0
