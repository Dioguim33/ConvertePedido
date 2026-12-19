@echo off
rem Mande este arquivo para quem vai usar: dois cliques instala (ou atualiza) e abre o programa.
title Instalar De-Para de Pedidos
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm 'https://raw.githubusercontent.com/Dioguim33/depara-pedidos/main/instalar.ps1' | iex"
