@echo off
rem Dois cliques: testa, sobe a versao e publica no GitHub (veja lancar-versao.ps1).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0lancar-versao.ps1" %*
pause
