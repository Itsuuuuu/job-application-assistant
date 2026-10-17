@echo off
rem Double-clic : lance l'assistant de candidature et l'ouvre dans le navigateur (Windows).
rem Pour l'arreter : ferme cette fenetre.
chcp 65001 >nul
cd /d "%~dp0"
set ADRESSE=http://127.0.0.1:8000

set PY=python
where py >nul 2>nul && set PY=py -3

if not exist ".venv\Scripts\python.exe" (
  echo Installation ^(une seule fois, environ une minute^)...
  %PY% -m venv .venv || goto erreur
  .venv\Scripts\python -m pip install -q -r code\requirements.txt || goto erreur
)
if not exist "code\.env" copy "code\.env.exemple" "code\.env" >nul

echo Assistant de candidature : %ADRESSE%
echo Ferme cette fenetre pour l'arreter.
cd code
..\.venv\Scripts\python -m app serveur
goto :eof

:erreur
echo Installation impossible : installe Python 3.10 ou plus recent depuis https://www.python.org
echo (coche "Add python.exe to PATH" pendant l'installation), puis relance.
pause
