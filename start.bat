@echo off
chcp 65001 >nul
cd /d "%~dp0"
fc /b requirements.txt .venv\ready >nul 2>&1 || call :install || (pause & exit /b 1)
.venv\Scripts\python -m orion %*
pause
exit /b

:install
set "PY="
for %%v in (3.13 3.12 3.14 3.11 3.10) do if not defined PY py -%%v -c "" >nul 2>&1 && set "PY=py -%%v"
if not defined PY python -c "import sys; sys.exit(not (3, 10) <= sys.version_info[:2] <= (3, 14))" >nul 2>&1 && set "PY=python"
if not defined PY (
  echo Potrzebny jest Python 3.13. Zainstaluj go ze strony python.org/downloads i sprobuj ponownie.
  exit /b 1
)
echo Instaluje biblioteki, to potrwa kilka minut...
%PY% -m venv --clear .venv || (echo Nie moge utworzyc folderu .venv. Zamknij inne okna bota i sprobuj ponownie. & exit /b 1)
.venv\Scripts\python -m pip install -q --disable-pip-version-check -r requirements.txt || (echo Instalacja nie powiodla sie. Sprawdz internet i sprobuj ponownie. & exit /b 1)
copy /y requirements.txt .venv\ready >nul
exit /b 0
