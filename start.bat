@echo off
chcp 65001 >nul
cd /d "%~dp0"
fc /b requirements.txt .venv\ready >nul 2>&1 || (
  echo Instaluje biblioteki, to potrwa kilka minut...
  py -3 -m venv .venv || (echo Zainstaluj Pythona ze strony python.org i sprobuj ponownie. & pause & exit /b 1)
  .venv\Scripts\python -m pip install -q -r requirements.txt || (echo Instalacja nie powiodla sie. & pause & exit /b 1)
  copy /y requirements.txt .venv\ready >nul
)
.venv\Scripts\python -m orion %*
pause
