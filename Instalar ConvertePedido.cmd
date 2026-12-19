@echo off
rem Mande este arquivo para quem vai usar: dois cliques instala (ou atualiza) e abre o programa.
rem Usa o instalar.ps1 da ultima versao publicada (Releases), nao o da branch main.
title Instalar ConvertePedido
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol = 'Tls12'; iex ((New-Object Net.WebClient).DownloadString('https://github.com/Dioguim33/ConvertePedido/releases/latest/download/instalar.ps1'))"
